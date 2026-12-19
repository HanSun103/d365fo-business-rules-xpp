"""Faults injected between journal creation and reconciliation.

Each one is something that can go wrong after the run has done its part, and states which
reconciliation checks must show a difference, and no others. Edits keep the voucher in
balance, because standard posting would refuse it otherwise.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Callable

from obm_reference.model import ZERO

from .journal import Books, Journal, post_journal
from .model import RECONCILED, PayData
from .reconciliation import ACCRUAL, EXPENSE, Reconciliation
from .run import PayRun


@dataclass(frozen=True)
class Fault:
    name: str
    description: str
    expected_checks: frozenset[str]
    inject: Callable[[Journal], None] = lambda journal: None
    posted: bool = True


def run_with_fault(data: PayData, fault: Fault) -> Reconciliation:
    run, books = PayRun(data), Books()
    journal = run.create_journal()
    fault.inject(journal)
    if fault.posted:
        post_journal(journal, books)
    return run.reconcile(books)


def detected(fault: Fault, result: Reconciliation) -> bool:
    return result.status != RECONCILED and result.failed_checks == fault.expected_checks


def _amount_edited(journal: Journal) -> None:
    journal.lines[0].debit += Decimal("100.00")
    journal.lines[-1].credit += Decimal("100.00")


def _wrong_department(journal: Journal) -> None:
    journal.lines[0].department = journal.lines[1].department


def _line_deleted(journal: Journal) -> None:
    journal.lines[-1].credit -= journal.lines.pop(0).debit


def _extra_line(journal: Journal) -> None:
    debit, credit = journal.lines[0], journal.lines[-1]
    amount = Decimal("500.00")
    journal.lines += [replace(debit, department="", debit=amount), replace(credit, debit=ZERO, credit=amount)]


FAULTS = [
    Fault("amount_edited", "100.00 is added to a department and to the credit.", frozenset({EXPENSE, ACCRUAL}), _amount_edited),
    Fault("wrong_department", "A department's pay is moved to another department.", frozenset({EXPENSE}), _wrong_department),
    Fault("line_deleted", "A department's line is deleted and the credit reduced to match.", frozenset({EXPENSE, ACCRUAL}), _line_deleted),
    Fault("not_posted", "The journal is left unposted.", frozenset({EXPENSE, ACCRUAL}), posted=False),
    Fault("extra_line", "A manual 500.00 without a department is added to the journal.", frozenset({EXPENSE, ACCRUAL}), _extra_line),
]
