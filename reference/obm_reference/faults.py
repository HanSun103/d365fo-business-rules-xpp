"""Faults injected between journal creation and reconciliation.

Each fault is something that can go wrong after the migration has done its part:
a journal edited before posting, wrong setup, a journal left unposted. Each one
states which reconciliation checks must show a difference, and no others.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Callable

from .batch import Batch
from .journals import CUSTOMER_JOURNAL, LEDGER_JOURNAL, VENDOR_JOURNAL, JournalLine
from .model import CUSTOMER, VENDOR, Dataset, key
from .posting import Books, post_journal
from .reconciliation import CLEARING, CONTROL, MAIN_ACCOUNT, RECONCILED, Reconciliation, reconcile


@dataclass(frozen=True)
class Fault:
    name: str
    description: str
    expected_checks: frozenset[str]
    inject: Callable[[Batch], None] = lambda batch: None
    unposted: tuple[str, ...] = ()


def run_with_fault(data: Dataset, fault: Fault) -> Reconciliation:
    batch = Batch(copy.deepcopy(data))
    journals = batch.create_journals()
    fault.inject(batch)
    books = Books()
    for journal in journals.values():
        if journal.name not in fault.unposted:
            post_journal(journal, batch.data, books)
    return reconcile(batch.data, batch.validation, journals, books)


def detected(fault: Fault, result: Reconciliation) -> bool:
    return (
        result.status != RECONCILED
        and result.failed_checks == fault.expected_checks
        and tuple(result.unposted_journals) == fault.unposted
    )


def _lines(batch: Batch, journal: str) -> list[JournalLine]:
    return batch.journals[journal].lines


def _first_ledger_account(batch: Batch) -> str:
    clearing = key(batch.data.settings.clearing_account)
    return next(l.account for l in _lines(batch, LEDGER_JOURNAL) if key(l.account) != clearing)


def _amount_edited(batch: Batch) -> None:
    line = next(l for l in _lines(batch, CUSTOMER_JOURNAL) if l.debit > 0)
    line.debit += Decimal("100.00")


def _line_deleted(batch: Batch) -> None:
    del _lines(batch, VENDOR_JOURNAL)[0]


def _wrong_customer(batch: Batch) -> None:
    line = _lines(batch, CUSTOMER_JOURNAL)[0]
    line.account = min(p.account for p in batch.data.target.customers.values() if p.account != line.account)


def _wrong_control_account(batch: Batch) -> None:
    data = batch.data
    in_use = {key(m.main_account) for m in data.account_map.values()} | {key(data.settings.clearing_account)}
    other = min(account for code, account in data.target.main_accounts.items() if code not in in_use)
    data.target.posting_profiles[(CUSTOMER, key(data.settings.posting_profile))] = other


def _wrong_exchange_rate(batch: Batch) -> None:
    line = next(l for l in _lines(batch, VENDOR_JOURNAL) if l.exchange_rate != 1)
    line.exchange_rate += Decimal("0.01")


def _wrong_department(batch: Batch) -> None:
    line = next(l for l in _lines(batch, LEDGER_JOURNAL) if l.department)
    line.department = min(d for d in batch.data.target.departments.values() if d != line.department)


def _extra_manual_line(batch: Batch) -> None:
    settings = batch.data.settings
    _lines(batch, LEDGER_JOURNAL).append(
        JournalLine(
            voucher="MANUAL-000001",
            trans_date=settings.cutover_date,
            account_type=LEDGER_JOURNAL,
            account=_first_ledger_account(batch),
            department="",
            currency=settings.accounting_currency,
            debit=Decimal("500.00"),
            credit=Decimal("0.00"),
            offset_account=settings.clearing_account,
        )
    )


def _line_duplicated(batch: Batch) -> None:
    lines = _lines(batch, CUSTOMER_JOURNAL)
    lines.append(replace(lines[0], voucher="OBM-AR-COPY01"))


def _wrong_offset_account(batch: Batch) -> None:
    _lines(batch, VENDOR_JOURNAL)[0].offset_account = _first_ledger_account(batch)


FAULTS = [
    Fault(
        "amount_edited",
        "A customer journal line is increased by 100.00 before posting.",
        frozenset({CUSTOMER, CONTROL, CLEARING}),
        _amount_edited,
    ),
    Fault(
        "line_deleted",
        "A vendor journal line is deleted before posting.",
        frozenset({VENDOR, CONTROL, CLEARING}),
        _line_deleted,
    ),
    Fault(
        "wrong_customer",
        "A customer journal line is moved to another customer. The ledger is right, the subledger is not.",
        frozenset({CUSTOMER}),
        _wrong_customer,
    ),
    Fault(
        "wrong_control_account",
        "The customer posting profile points at a main account that is not the mapped control account.",
        frozenset({CONTROL, MAIN_ACCOUNT}),
        _wrong_control_account,
    ),
    Fault(
        "wrong_exchange_rate",
        "A foreign-currency vendor line is posted at the cutover rate plus 0.01.",
        frozenset({VENDOR, CONTROL, CLEARING}),
        _wrong_exchange_rate,
    ),
    Fault(
        "wrong_department",
        "A ledger journal line is moved to another department.",
        frozenset({MAIN_ACCOUNT}),
        _wrong_department,
    ),
    Fault(
        "journal_not_posted",
        "The vendor journal is left unposted.",
        frozenset({VENDOR, CONTROL, CLEARING}),
        unposted=(VENDOR_JOURNAL,),
    ),
    Fault(
        "extra_manual_line",
        "A manual line of 500.00 against the clearing account is added to the ledger journal.",
        frozenset({MAIN_ACCOUNT, CLEARING}),
        _extra_manual_line,
    ),
    Fault(
        "line_duplicated",
        "A customer journal line is copied, so the invoice is posted twice.",
        frozenset({CUSTOMER, CONTROL, CLEARING}),
        _line_duplicated,
    ),
    Fault(
        "wrong_offset_account",
        "A vendor journal line offsets to an ordinary main account instead of the clearing account.",
        frozenset({MAIN_ACCOUNT, CLEARING}),
        _wrong_offset_account,
    ),
]
