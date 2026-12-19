"""Row validation (section 3) and batch gates (section 4)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal

from .model import (
    CUSTOMER,
    CUSTOMER_CONTROL,
    LEDGER,
    PARTY_TYPES,
    REJECTED,
    RETAINED_EARNINGS,
    SKIPPED,
    VALID,
    VENDOR,
    VENDOR_CONTROL,
    Dataset,
    OpenItem,
    TrialBalanceRow,
    key,
    round_money,
)


@dataclass(frozen=True)
class RowResult:
    line_number: int
    status: str
    codes: tuple[str, ...] = ()

    @property
    def code_text(self) -> str:
        return ";".join(self.codes)


@dataclass(frozen=True)
class Totals:
    """Gate figures in accounting currency, from all rows as loaded."""

    debit: Decimal
    credit: Decimal
    customer_items: Decimal
    customer_control: Decimal
    vendor_items: Decimal
    vendor_control: Decimal


@dataclass(frozen=True)
class Validation:
    trial_balance: list[RowResult]
    open_items: list[RowResult]
    totals: Totals
    gates: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return not self.gates


def validate(data: Dataset) -> Validation:
    trial_balance = validate_trial_balance(data)
    open_items = validate_open_items(data)
    totals = batch_totals(data)
    rejected = any(r.status == REJECTED for r in trial_balance + open_items)
    return Validation(trial_balance, open_items, totals, evaluate_gates(data, totals, rejected))


# --- trial balance rows -------------------------------------------------------


def validate_trial_balance(data: Dataset) -> list[RowResult]:
    copies = Counter(_trial_balance_key(row) for row in data.trial_balance)
    results = []
    for row in data.trial_balance:
        codes = _trial_balance_codes(row, data, copies)
        if codes:
            status = REJECTED
        elif row.debit == 0 and row.credit == 0:
            status = SKIPPED
        else:
            status = VALID
        results.append(RowResult(row.line_number, status, tuple(codes)))
    return results


def _trial_balance_key(row: TrialBalanceRow) -> tuple[str, str]:
    return key(row.legacy_account), key(row.department)


def _trial_balance_codes(row: TrialBalanceRow, data: Dataset, copies: Counter) -> list[str]:
    codes = []
    mapping = data.mapping(row.legacy_account)
    if mapping is None:
        codes.append("T01")
    if row.debit < 0 or row.credit < 0 or (row.debit != 0 and row.credit != 0):
        codes.append("T02")
    if copies[_trial_balance_key(row)] > 1:
        codes.append("T03")
    if key(row.department) and key(row.department) not in data.target.departments:
        codes.append("T04")
    if mapping is not None:
        main_account = key(mapping.main_account)
        if main_account not in data.target.main_accounts:
            codes.append("T05")
        reserved = data.control_accounts() | {key(data.settings.clearing_account)}
        if mapping.treatment in (LEDGER, RETAINED_EARNINGS) and main_account in reserved:
            codes.append("T06")
    return codes


# --- open item rows -----------------------------------------------------------


def validate_open_items(data: Dataset) -> list[RowResult]:
    copies = Counter(_open_item_key(item) for item in data.open_items)
    results = []
    for item in data.open_items:
        codes = _open_item_codes(item, data, copies)
        results.append(RowResult(item.line_number, REJECTED if codes else VALID, tuple(codes)))
    return results


def _open_item_key(item: OpenItem) -> tuple[str, str, str]:
    return item.party_type, key(item.party_account), key(item.invoice)


def _open_item_codes(item: OpenItem, data: Dataset, copies: Counter) -> list[str]:
    codes = []
    invoice_is_blank = not key(item.invoice)
    if key(item.party_account) not in data.target.parties(item.party_type):
        codes.append("I01")
    if not invoice_is_blank and copies[_open_item_key(item)] > 1:
        codes.append("I02")
    if item.invoice_date > data.settings.cutover_date:
        codes.append("I03")
    rate = data.rate(item.currency)
    if rate is None:
        codes.append("I04")
    elif round_money(item.amount_currency * rate) != item.amount_accounting:
        codes.append("I05")
    if invoice_is_blank or item.amount_currency == 0:
        codes.append("I06")
    if item.due_date < item.invoice_date:
        codes.append("I07")
    return codes


# --- batch gates --------------------------------------------------------------


def batch_totals(data: Dataset) -> Totals:
    def control_balance(treatment: str) -> Decimal:
        rows = [r for r in data.trial_balance if (m := data.mapping(r.legacy_account)) and m.treatment == treatment]
        return sum((r.debit - r.credit for r in rows), Decimal(0))

    def items(party_type: str) -> Decimal:
        return sum((i.amount_accounting for i in data.open_items if i.party_type == party_type), Decimal(0))

    return Totals(
        debit=sum((r.debit for r in data.trial_balance), Decimal(0)),
        credit=sum((r.credit for r in data.trial_balance), Decimal(0)),
        customer_items=items(CUSTOMER),
        customer_control=control_balance(CUSTOMER_CONTROL),
        vendor_items=items(VENDOR),
        vendor_control=-control_balance(VENDOR_CONTROL),
    )


def evaluate_gates(data: Dataset, totals: Totals, any_row_rejected: bool) -> tuple[str, ...]:
    gates = []
    if any_row_rejected:
        gates.append("B01")
    if totals.debit != totals.credit:
        gates.append("B02")
    if totals.customer_items != totals.customer_control:
        gates.append("B03")
    if totals.vendor_items != totals.vendor_control:
        gates.append("B04")
    if not data.trial_balance:
        gates.append("B05")
    if key(data.settings.clearing_account) not in data.target.main_accounts:
        gates.append("B06")
    if any(len(data.control_accounts(party_type)) > 1 for party_type in PARTY_TYPES):
        gates.append("B07")
    if any(_posts_to_unmapped_control(data, party_type) for party_type in PARTY_TYPES):
        gates.append("B08")
    return tuple(gates)


def _posts_to_unmapped_control(data: Dataset, party_type: str) -> bool:
    """Whether the posting profile would send this party type's open items to the wrong account."""
    if not any(item.party_type == party_type for item in data.open_items):
        return False
    account = data.target.posting_profiles.get((party_type, key(data.settings.posting_profile)))
    return account is None or key(account) not in data.control_accounts(party_type)
