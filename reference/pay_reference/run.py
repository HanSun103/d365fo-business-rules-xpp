"""One pay run: calculate, let a person decide, create the journal, reconcile."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal

from obm_reference.model import key, round_money

from .checks import calculate_lines
from .journal import Books, Journal, build_journal, post_journal
from .model import APPROVED, CALCULATED, JOURNAL_CREATED, OPEN, Decision, PayData, PayLine, Refused
from .reconciliation import Reconciliation, reconcile

NEVER_APPROVED = {"P02", "P09"}  # unclear who would be paid


class PayRun:
    def __init__(self, data: PayData):
        self.data = data
        self.lines: list[PayLine] = []
        self.decisions: list[Decision] = []  # lapsed ones stay, as history
        self.journal: Journal | None = None
        self.status = OPEN

    def calculate(self) -> list[PayLine]:
        self._require_no_journal()
        self.lines = calculate_lines(self.data)
        self._apply_decisions()
        return self.lines

    @property
    def open_lines(self) -> list[PayLine]:
        return [line for line in self.lines if line.status == OPEN]

    # --- decisions (section 5) ---

    def approve(self, line: PayLine, amount: Decimal, reason: str, user: str, time: datetime) -> Decision:
        """Approve an amount once for the line as the person sees it."""
        return self.record(Decision(line.line_number, round_money(amount), reason, user, time, seen=line.case))

    def record(self, decision: Decision) -> Decision:
        self._require_no_journal()
        if not decision.reason.strip():
            raise Refused("a reason is required")
        if decision.amount < 0:
            raise Refused("the amount must be zero or positive")
        if key(decision.user) == key(self.data.settings.created_by):
            raise Refused("the person who created the run cannot decide on its lines")
        if blocked := NEVER_APPROVED.intersection(decision.seen.codes):
            raise Refused(f"a line with {', '.join(sorted(blocked))} cannot be approved: fix the source")
        line = next((l for l in self.lines if l.line_number == decision.line_number), None)
        if line is None or line.status == APPROVED or not decision.seen.codes:
            raise Refused(f"line {decision.line_number} is not open")
        self.decisions.append(decision)
        self._apply_decisions()
        return decision

    def _apply_decisions(self) -> None:
        """Let decisions on another case lapse for good, and put the others on their lines."""
        lines = {line.line_number: line for line in self.lines}
        counting = {}
        for decision in self.decisions:
            line = lines.get(decision.line_number)
            if line is None or not decision.seen.is_same_as(line.case):
                decision.lapsed = True
            if not decision.lapsed:
                counting[decision.line_number] = decision
        self.lines = [replace(line, decision=counting.get(line.line_number)) for line in self.lines]
        self.status = OPEN if self.open_lines else CALCULATED

    # --- journal and reconciliation (section 7) ---

    def create_journal(self) -> Journal:
        """Once. The run is calculated again first, so a changed source cannot slip through."""
        self.calculate()
        if self.open_lines:
            raise Refused(f"lines still open: {len(self.open_lines)}")
        if not any(line.pays > 0 for line in self.lines):
            raise Refused("no line pays more than zero")
        self.journal = build_journal(self.data.settings, self.lines)
        self.status = JOURNAL_CREATED
        return self.journal

    def reconcile(self, books: Books) -> Reconciliation:
        if self.journal is None:
            raise Refused("there is no journal to reconcile")
        result = reconcile(self.data.settings, self.lines, self.journal, books)
        self.status = result.status
        return result

    def _require_no_journal(self) -> None:
        if self.journal is not None:
            raise Refused("the run already has its journal, nothing in it changes any more")


@dataclass
class Outcome:
    run: PayRun
    reconciliation: Reconciliation | None = None
    refused: str = ""  # why there is no journal


def finish(run: PayRun) -> Outcome:
    """Create the journal if the rules allow it, post it as a finance user would, and reconcile."""
    books = Books()
    try:
        post_journal(run.create_journal(), books)
    except Refused as refused:
        return Outcome(run, refused=str(refused))
    return Outcome(run, run.reconcile(books))
