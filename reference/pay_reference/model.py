"""Data shared by every step. Money is always Decimal, never float."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import Decimal

from obm_reference.model import key

CALCULATED = "Calculated"
OPEN = "Open"
APPROVED = "Approved"

JOURNAL_CREATED = "JournalCreated"
RECONCILED = "Reconciled"


class Refused(Exception):
    """A step the rules do not allow. The message says why."""


def title_key(raw_title: str) -> str:
    """Comparison form of a raw title: case and extra spaces do not matter."""
    return key(" ".join(raw_title.split()))


@dataclass(frozen=True)
class Settings:
    run: str
    period_start: date
    period_end: date
    journal_name: str
    expense_account: str
    accrual_account: str
    created_by: str


@dataclass(frozen=True)
class TitleEntry:
    raw_title: str
    role: str
    approved_by: str
    approved_at: datetime


@dataclass(frozen=True)
class PayRule:
    rule: str
    role: str
    level: str  # blank = any
    department: str  # blank = any
    rate: Decimal
    valid_from: date
    valid_to: date | None = None  # inclusive; None = no end

    def valid_on(self, day: date) -> bool:
        return self.valid_from <= day and (self.valid_to is None or day <= self.valid_to)

    @property
    def filled_fields(self) -> int:
        return bool(self.level) + bool(self.department)


@dataclass(frozen=True)
class Employee:
    line_number: int
    employee: str
    raw_title: str
    level: str
    department: str
    hours: Decimal


@dataclass(frozen=True)
class ApprovedPay:
    employee: str
    amount: Decimal


@dataclass
class PayData:
    """Dictionaries are keyed by the comparison form of the code or title."""

    settings: Settings
    title_map: dict[str, TitleEntry]
    rules: list[PayRule]
    employees: list[Employee]
    approved: dict[str, ApprovedPay]


@dataclass(frozen=True)
class Case:
    """Everything a person sees on a line when deciding (section 5)."""

    employee: str
    raw_title: str
    level: str
    department: str
    hours: Decimal | None
    codes: tuple[str, ...]
    calculated: Decimal | None
    approved: Decimal | None

    def is_same_as(self, other: Case) -> bool:
        return self._comparable() == other._comparable()

    def _comparable(self) -> Case:
        """Codes and titles in comparison form, so typing one differently is not another case."""
        return replace(
            self,
            employee=key(self.employee),
            raw_title=title_key(self.raw_title),
            level=key(self.level),
            department=key(self.department),
        )


@dataclass
class Decision:
    """An amount approved once. It counts only for the case the person saw."""

    line_number: int | None
    amount: Decimal
    reason: str
    user: str
    time: datetime
    seen: Case
    lapsed: bool = False


@dataclass(frozen=True)
class PayLine:
    line_number: int | None  # None for P09
    employee: str
    raw_title: str = ""
    level: str = ""
    department: str = ""
    hours: Decimal | None = None
    role: str = ""
    rule: PayRule | None = None  # the rule the amount was calculated with
    calculated: Decimal | None = None
    approved: Decimal | None = None
    codes: tuple[str, ...] = ()
    decision: Decision | None = None  # only a decision that counts now

    @property
    def case(self) -> Case:
        return Case(
            self.employee, self.raw_title, self.level, self.department, self.hours,
            self.codes, self.calculated, self.approved,
        )

    @property
    def status(self) -> str:
        if not self.codes:
            return CALCULATED
        return APPROVED if self.decision else OPEN

    @property
    def pays(self) -> Decimal | None:
        """What the line puts in the journal. An open line pays nothing yet."""
        return {CALCULATED: self.calculated, APPROVED: self.decision and self.decision.amount, OPEN: None}[self.status]

    @property
    def code_text(self) -> str:
        return ";".join(self.codes)
