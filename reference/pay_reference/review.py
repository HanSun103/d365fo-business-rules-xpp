"""Apply what people decided: first the suggestions (section 6), then the decisions (section 5).

A review folder is optional and holds one or both files. decisions.csv keeps the case the
person saw, so a decision that was right for an earlier calculation lapses here as well.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from obm_reference.tables import LoadError, read_table

from . import files
from .loader import parse_money, parse_number, parse_time
from .model import Case, Decision, Refused
from .run import PayRun
from .suggestions import Suggestion

SUGGESTION_FIELDS = ["raw_title", "role", "reason", "answer", "user", "time"]
DECISION_FIELDS = [
    "line_number", "amount", "reason", "user", "time",
    "seen_employee", "seen_raw_title", "seen_level", "seen_department", "seen_hours",
    "seen_codes", "seen_calculated", "seen_approved",
]


@dataclass
class Review:
    """The rows of both files, each with the outcome in status and, if refused, why in note."""

    suggestions: list[dict] = field(default_factory=list)
    decisions: list[dict] = field(default_factory=list)


def apply_review(run: PayRun, folder: Path) -> Review:
    review = Review()
    for row in _rows(folder / files.SUGGESTIONS, SUGGESTION_FIELDS):
        suggestion = Suggestion(row["raw_title"], row["role"], row["reason"])
        note = _refusal(_answer, suggestion, row, run)
        review.suggestions.append({**row, "status": "Refused" if note else suggestion.status, "note": note})
    run.calculate()

    recorded = []
    for row in _rows(folder / files.DECISIONS, DECISION_FIELDS):
        decision = _decision(row)
        note = _refusal(run.record, decision)
        recorded.append((row, decision, note))
    for row, decision, note in recorded:
        status = "Refused" if note else "Lapsed" if decision.lapsed else "Counts"
        review.decisions.append({**row, "status": status, "note": note})
    return review


def _rows(path: Path, fields: list[str]) -> list[dict[str, str]]:
    rows = read_table(path) if path.exists() else []
    if any(list(row) != fields for row in rows):
        # Also keeps employees, hours, rates and amounts out of the suggestions.
        raise LoadError(f"{path.name}: the columns must be {', '.join(fields)}")
    return rows


def _answer(suggestion: Suggestion, row: dict[str, str], run: PayRun) -> None:
    if row["answer"] == "accept":
        suggestion.accept(run.data, row["user"], parse_time(row["time"]))
    elif row["answer"] == "reject":
        suggestion.reject(row["user"], parse_time(row["time"]))
    elif row["answer"]:
        raise LoadError(f"{files.SUGGESTIONS}: the answer is accept, reject or blank, not '{row['answer']}'")


def _decision(row: dict[str, str]) -> Decision:
    return Decision(
        line_number=int(row["line_number"]) if row["line_number"] else None,
        amount=parse_money(row["amount"]),
        reason=row["reason"],
        user=row["user"],
        time=parse_time(row["time"]),
        seen=Case(
            employee=row["seen_employee"],
            raw_title=row["seen_raw_title"],
            level=row["seen_level"],
            department=row["seen_department"],
            hours=parse_number(row["seen_hours"]) if row["seen_hours"] else None,
            codes=tuple(filter(None, row["seen_codes"].split(";"))),
            calculated=parse_money(row["seen_calculated"]) if row["seen_calculated"] else None,
            approved=parse_money(row["seen_approved"]) if row["seen_approved"] else None,
        ),
    )


def _refusal(action, *arguments) -> str:
    try:
        action(*arguments)
    except Refused as refused:
        return str(refused)
    return ""
