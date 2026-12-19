"""Data shared by every step. Money is always Decimal, never float."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
ZERO = Decimal("0.00")

LEDGER = "Ledger"
RETAINED_EARNINGS = "RetainedEarnings"
CUSTOMER_CONTROL = "CustomerControl"
VENDOR_CONTROL = "VendorControl"
TREATMENTS = (LEDGER, RETAINED_EARNINGS, CUSTOMER_CONTROL, VENDOR_CONTROL)

CUSTOMER = "Customer"
VENDOR = "Vendor"
PARTY_TYPES = (CUSTOMER, VENDOR)
CONTROL_TREATMENT = {CUSTOMER: CUSTOMER_CONTROL, VENDOR: VENDOR_CONTROL}

VALID = "Valid"
SKIPPED = "Skipped"
REJECTED = "Rejected"


def round_money(amount: Decimal) -> Decimal:
    """Two decimals, half away from zero (decimal calls this ROUND_HALF_UP)."""
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def key(code: str) -> str:
    """Comparison form of a code: D365 ignores case and surrounding spaces."""
    return code.strip().casefold()


@dataclass(frozen=True)
class Settings:
    legal_entity: str
    accounting_currency: str
    cutover_date: date
    clearing_account: str
    posting_profile: str


@dataclass(frozen=True)
class MapRow:
    legacy_account: str
    treatment: str
    main_account: str


@dataclass(frozen=True)
class TrialBalanceRow:
    line_number: int
    legacy_account: str
    department: str
    debit: Decimal
    credit: Decimal


@dataclass(frozen=True)
class OpenItem:
    line_number: int
    party_type: str
    party_account: str
    invoice: str
    invoice_date: date
    due_date: date
    currency: str
    amount_currency: Decimal
    amount_accounting: Decimal


@dataclass(frozen=True)
class Party:
    account: str
    name: str = ""
    default_department: str = ""


@dataclass
class Target:
    """The D365 master data the rules look up. Dictionaries are keyed by key()."""

    main_accounts: dict[str, str]
    departments: dict[str, str]  # active values only
    customers: dict[str, Party]
    vendors: dict[str, Party]
    posting_profiles: dict[tuple[str, str], str]  # (party type, profile) -> control account

    def parties(self, party_type: str) -> dict[str, Party]:
        return self.customers if party_type == CUSTOMER else self.vendors


@dataclass
class Dataset:
    settings: Settings
    account_map: dict[str, MapRow]
    rates: dict[str, Decimal]
    trial_balance: list[TrialBalanceRow]
    open_items: list[OpenItem]
    target: Target

    def mapping(self, legacy_account: str) -> MapRow | None:
        return self.account_map.get(key(legacy_account))

    def rate(self, currency: str) -> Decimal | None:
        if key(currency) == key(self.settings.accounting_currency):
            return Decimal(1)
        return self.rates.get(key(currency))

    def control_accounts(self, party_type: str | None = None) -> set[str]:
        """Main accounts (as keys) that the map uses as control accounts."""
        wanted = [CONTROL_TREATMENT[party_type]] if party_type else list(CONTROL_TREATMENT.values())
        return {key(m.main_account) for m in self.account_map.values() if m.treatment in wanted}
