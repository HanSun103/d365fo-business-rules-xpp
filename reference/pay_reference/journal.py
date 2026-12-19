"""Build the one unposted general journal, and imitate its posting (section 7)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from obm_reference.model import ZERO, key

from .model import PayLine, Refused, Settings

VOUCHER = "PAY-000001"


@dataclass
class JournalLine:
    voucher: str
    trans_date: date
    account: str
    department: str
    debit: Decimal
    credit: Decimal


@dataclass
class Journal:
    name: str
    lines: list[JournalLine] = field(default_factory=list)
    posted: bool = False


@dataclass(frozen=True)
class LedgerEntry:
    voucher: str
    account: str
    department: str
    amount: Decimal  # debit positive


@dataclass
class Books:
    ledger: list[LedgerEntry] = field(default_factory=list)


def pay_per_department(lines: list[PayLine]) -> dict[str, Decimal]:
    """What the lines pay, ordered by department, zero sums left out."""
    names: dict[str, str] = {}  # departments differ in case only: the first spelling is used
    totals: dict[str, Decimal] = {}
    for line in lines:
        code = key(line.department)
        names.setdefault(code, line.department)
        totals[code] = totals.get(code, ZERO) + line.pays
    return {names[code]: totals[code] for code in sorted(totals) if totals[code] != 0}


def build_journal(settings: Settings, lines: list[PayLine]) -> Journal:
    departments = pay_per_department(lines)

    def line(account: str, department: str, debit: Decimal, credit: Decimal) -> JournalLine:
        return JournalLine(VOUCHER, settings.period_end, account, department, debit, credit)

    debits = [line(settings.expense_account, name, amount, ZERO) for name, amount in departments.items()]
    credit = line(settings.accrual_account, "", ZERO, sum(departments.values(), ZERO))
    return Journal(settings.journal_name, debits + [credit])


def post_journal(journal: Journal, books: Books) -> None:
    """A small stand-in for standard posting: once, and only if the voucher balances."""
    if journal.posted:
        raise Refused("the journal is already posted")
    entries = [LedgerEntry(l.voucher, l.account, l.department, l.debit - l.credit) for l in journal.lines]
    if sum(entry.amount for entry in entries) != 0:
        raise Refused("the voucher does not balance")
    books.ledger.extend(entries)
    journal.posted = True
