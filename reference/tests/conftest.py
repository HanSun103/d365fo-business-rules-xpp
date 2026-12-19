"""A company small enough to check by hand, used by the rule tests."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from obm_reference.model import Dataset, MapRow, OpenItem, Party, Settings, Target, TrialBalanceRow, key

ROOT = Path(__file__).resolve().parents[2]
CUTOVER = date(2026, 12, 31)


def D(text: str) -> Decimal:
    return Decimal(text)


def tb(line: int, account: str, department: str = "", debit: str = "0", credit: str = "0") -> TrialBalanceRow:
    return TrialBalanceRow(line, account, department, D(debit), D(credit))


def item(
    line: int,
    party_type: str = "Customer",
    party: str = "C1",
    invoice: str | None = None,
    currency: str = "CAD",
    amount: str = "100.00",
    accounting: str | None = None,
    invoice_date: date = date(2026, 12, 1),
    due_date: date = date(2026, 12, 31),
) -> OpenItem:
    """An open item that is valid unless a test changes something."""
    return OpenItem(
        line, party_type, party, f"INV-{line}" if invoice is None else invoice,
        invoice_date, due_date, currency, D(amount), D(amount if accounting is None else accounting),
    )


def make_data(trial_balance=(), open_items=(), account_map=None) -> Dataset:
    account_map = account_map or [
        MapRow("1000", "Ledger", "110100"),
        MapRow("1001", "Ledger", "110100"),
        MapRow("1200", "CustomerControl", "120000"),
        MapRow("2000", "VendorControl", "200000"),
        MapRow("3100", "Ledger", "310000"),
        MapRow("4000", "RetainedEarnings", "310000"),
        MapRow("6000", "RetainedEarnings", "310000"),
        MapRow("Cash-A", "Ledger", "110100"),
    ]
    target = Target(
        main_accounts={a: a for a in ("110100", "120000", "120500", "200000", "310000", "999000")},
        departments={"sales": "SALES", "ops": "OPS"},
        customers={"c1": Party("C1"), "c2": Party("C2", default_department="SALES"), "x1": Party("X1")},
        vendors={"v1": Party("V1"), "v2": Party("V2", default_department="OPS"), "x1": Party("X1")},  # X1 is both
        posting_profiles={("Customer", "gen"): "120000", ("Vendor", "gen"): "200000"},
    )
    return Dataset(
        settings=Settings("NLK", "CAD", CUTOVER, "999000", "GEN"),
        account_map={key(m.legacy_account): m for m in account_map},
        rates={"usd": D("1.25"), "eur": D("1.5")},
        trial_balance=list(trial_balance),
        open_items=list(open_items),
        target=target,
    )


@pytest.fixture
def small_batch() -> Dataset:
    """Balanced: receivables 1,125.00 (one invoice of USD 900), payables 400.00, profit 500.00."""
    return make_data(
        trial_balance=[
            tb(1, "1000", "", debit="775.00"),
            tb(2, "1001", "SALES", debit="300.00"),
            tb(3, "1200", "SALES", debit="1125.00"),
            tb(4, "2000", "", credit="400.00"),
            tb(5, "3100", "", credit="1300.00"),
            tb(6, "4000", "SALES", credit="2000.00"),
            tb(7, "6000", "OPS", debit="1500.00"),
        ],
        open_items=[
            item(1, "Customer", "C2", currency="USD", amount="900.00", accounting="1125.00"),
            item(2, "Vendor", "V1", amount="450.00"),
            item(3, "Vendor", "V2", amount="-50.00"),
        ],
    )
