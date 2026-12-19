"""Build the unposted general journals (section 5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from .model import CUSTOMER, LEDGER, RETAINED_EARNINGS, VALID, VENDOR, ZERO, Dataset, TrialBalanceRow, key
from .validation import RowResult, Validation

LEDGER_JOURNAL = "Ledger"
CUSTOMER_JOURNAL = "Customer"
VENDOR_JOURNAL = "Vendor"
JOURNALS = (LEDGER_JOURNAL, CUSTOMER_JOURNAL, VENDOR_JOURNAL)
VOUCHER_PREFIX = {LEDGER_JOURNAL: "OBM-GL", CUSTOMER_JOURNAL: "OBM-AR", VENDOR_JOURNAL: "OBM-AP"}


@dataclass
class JournalLine:
    voucher: str
    trans_date: date
    account_type: str  # Ledger, Customer or Vendor
    account: str
    department: str
    currency: str
    debit: Decimal
    credit: Decimal
    exchange_rate: Decimal = Decimal(1)
    offset_account: str = ""
    invoice: str = ""
    document_date: date | None = None
    due_date: date | None = None
    posting_profile: str = ""


@dataclass
class Journal:
    name: str
    lines: list[JournalLine] = field(default_factory=list)
    posted: bool = False


def build_journals(data: Dataset, validation: Validation) -> dict[str, Journal]:
    """Up to three journals: one that would have no lines is not created."""
    lines = {
        LEDGER_JOURNAL: _ledger_lines(data, validation.trial_balance),
        CUSTOMER_JOURNAL: _party_lines(data, validation.open_items, CUSTOMER),
        VENDOR_JOURNAL: _party_lines(data, validation.open_items, VENDOR),
    }
    return {name: Journal(name, lines[name]) for name in JOURNALS if lines[name]}


def ledger_groups(data: Dataset, results: list[RowResult]) -> dict[tuple[str, str], Decimal]:
    """Debit less credit per target main account and department, zero groups left out."""
    valid = {r.line_number for r in results if r.status == VALID}
    sums: dict[tuple[str, str], Decimal] = {}
    for row in data.trial_balance:
        if row.line_number in valid:
            target = _target(row, data)
            sums[target] = sums.get(target, Decimal(0)) + row.debit - row.credit
    return {target: sums[target] for target in sorted(sums) if sums[target] != 0}


def _target(row: TrialBalanceRow, data: Dataset) -> tuple[str, str]:
    """Main account and department a valid row lands on, spelled as D365 stores them."""
    mapping = data.mapping(row.legacy_account)
    if mapping.treatment not in (LEDGER, RETAINED_EARNINGS):
        return data.settings.clearing_account, ""
    main_account = data.target.main_accounts[key(mapping.main_account)]
    if mapping.treatment == RETAINED_EARNINGS:
        return main_account, ""
    return main_account, data.target.departments.get(key(row.department), "")


def _ledger_lines(data: Dataset, results: list[RowResult]) -> list[JournalLine]:
    voucher = f"{VOUCHER_PREFIX[LEDGER_JOURNAL]}-000001"
    return [
        JournalLine(
            voucher=voucher,
            trans_date=data.settings.cutover_date,
            account_type=LEDGER_JOURNAL,
            account=main_account,
            department=department,
            currency=data.settings.accounting_currency,
            debit=max(amount, ZERO),
            credit=max(-amount, ZERO),
        )
        for (main_account, department), amount in ledger_groups(data, results).items()
    ]


def _party_lines(data: Dataset, results: list[RowResult], party_type: str) -> list[JournalLine]:
    valid = {r.line_number for r in results if r.status == VALID}
    items = sorted(
        (i for i in data.open_items if i.party_type == party_type and i.line_number in valid),
        key=lambda i: i.line_number,
    )
    lines = []
    for number, item in enumerate(items, start=1):
        # A positive amount is owed: by the customer (debit) or to the vendor (credit).
        amount = item.amount_currency if party_type == CUSTOMER else -item.amount_currency
        lines.append(
            JournalLine(
                voucher=f"{VOUCHER_PREFIX[party_type]}-{number:06d}",
                trans_date=data.settings.cutover_date,
                account_type=party_type,
                account=data.target.parties(party_type)[key(item.party_account)].account,
                department="",
                currency=item.currency.upper(),
                debit=max(amount, ZERO),
                credit=max(-amount, ZERO),
                exchange_rate=data.rate(item.currency),
                offset_account=data.settings.clearing_account,
                invoice=item.invoice,
                document_date=item.invoice_date,
                due_date=item.due_date,
                posting_profile=data.settings.posting_profile,
            )
        )
    return lines
