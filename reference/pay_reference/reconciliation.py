"""Compare what was posted with what the lines pay (section 7)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from obm_reference.model import ZERO, key

from .journal import Books, Journal, pay_per_department
from .model import JOURNAL_CREATED, RECONCILED, PayLine, Settings

EXPENSE = "Expense"  # per account and department
ACCRUAL = "Accrual"  # the accrual account in total
CHECKS = (EXPENSE, ACCRUAL)

Key = tuple[str, str, str]  # check, account, department


@dataclass(frozen=True)
class ReconLine:
    check: str
    account: str
    department: str
    expected: Decimal
    posted: Decimal

    @property
    def difference(self) -> Decimal:
        return self.posted - self.expected


@dataclass(frozen=True)
class Reconciliation:
    lines: list[ReconLine]
    journal_posted: bool

    @property
    def differences(self) -> list[ReconLine]:
        return [line for line in self.lines if line.difference != 0]

    @property
    def failed_checks(self) -> set[str]:
        return {line.check for line in self.differences}

    @property
    def status(self) -> str:
        return RECONCILED if self.journal_posted and not self.differences else JOURNAL_CREATED


def reconcile(settings: Settings, lines: list[PayLine], journal: Journal, books: Books) -> Reconciliation:
    """Look from both sides: what is missing, and what nobody expected."""
    departments = pay_per_department(lines)
    expected: dict[Key, Decimal] = {(EXPENSE, settings.expense_account, d): amount for d, amount in departments.items()}
    expected[(ACCRUAL, settings.accrual_account, "")] = -sum(departments.values(), ZERO)

    posted: dict[Key, Decimal] = defaultdict(Decimal)
    for entry in books.ledger:
        if key(entry.account) == key(settings.accrual_account):
            posted[(ACCRUAL, settings.accrual_account, "")] += entry.amount
        else:
            posted[(EXPENSE, entry.account, entry.department)] += entry.amount
    return Reconciliation(
        [
            ReconLine(*where, expected.get(where, ZERO), posted.get(where, ZERO))
            for where in sorted(expected.keys() | posted.keys(), key=lambda k: (CHECKS.index(k[0]), k[1:]))
        ],
        journal.posted,
    )
