"""Read a data folder into a Dataset.

Structural problems (unreadable number, unknown treatment, repeated line number)
stop the load with a LoadError. They are not business rules: the DMF import would
refuse such a file before any rule runs.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import tables
from .model import PARTY_TYPES, TREATMENTS, Dataset, MapRow, OpenItem, Party, Settings, Target, TrialBalanceRow, key
from .tables import LoadError


def load_dataset(folder: Path | str) -> Dataset:
    folder = Path(folder)
    return Dataset(
        settings=_settings(folder / tables.SETTINGS),
        account_map=_account_map(folder / tables.ACCOUNT_MAP),
        rates=_rates(folder / tables.RATES),
        trial_balance=_unique_lines(folder / tables.TRIAL_BALANCE, _trial_balance_row),
        open_items=_unique_lines(folder / tables.OPEN_ITEMS, _open_item),
        target=_target(folder),
    )


def _settings(path: Path) -> Settings:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return Settings(
        legal_entity=raw["legal_entity"],
        accounting_currency=raw["accounting_currency"],
        cutover_date=date.fromisoformat(raw["cutover_date"]),
        clearing_account=raw["clearing_account"],
        posting_profile=raw["posting_profile"],
    )


def _account_map(path: Path) -> dict[str, MapRow]:
    result: dict[str, MapRow] = {}
    for row in tables.read_table(path):
        entry = MapRow(row["legacy_account"], _choice(row["treatment"], TREATMENTS, path), row["main_account"])
        if key(entry.legacy_account) in result:
            raise LoadError(f"{path.name}: legacy account {entry.legacy_account} is mapped twice")
        result[key(entry.legacy_account)] = entry
    return result


def _rates(path: Path) -> dict[str, Decimal]:
    rates = {key(row["currency"]): _decimal(row["rate"], path) for row in tables.read_table(path)}
    if any(rate <= 0 for rate in rates.values()):
        raise LoadError(f"{path.name}: a rate must be greater than zero")
    return rates


def _unique_lines(path: Path, parse) -> list:
    rows = [parse(row, path) for row in tables.read_table(path)]
    numbers = [row.line_number for row in rows]
    if len(set(numbers)) != len(numbers):
        raise LoadError(f"{path.name}: a line number is used more than once")
    return rows


def _trial_balance_row(row: dict[str, str], path: Path) -> TrialBalanceRow:
    return TrialBalanceRow(
        line_number=int(row["line_number"]),
        legacy_account=row["legacy_account"],
        department=row["department"],
        debit=_money(row["debit"], path),
        credit=_money(row["credit"], path),
    )


def _open_item(row: dict[str, str], path: Path) -> OpenItem:
    try:
        invoice_date, due_date = date.fromisoformat(row["invoice_date"]), date.fromisoformat(row["due_date"])
    except ValueError as error:
        raise LoadError(f"{path.name} line {row['line_number']}: {error}") from error
    return OpenItem(
        line_number=int(row["line_number"]),
        party_type=_choice(row["party_type"], PARTY_TYPES, path),
        party_account=row["party_account"],
        invoice=row["invoice"],
        invoice_date=invoice_date,
        due_date=due_date,
        currency=row["currency"],
        amount_currency=_money(row["amount_currency"], path),
        amount_accounting=_money(row["amount_accounting"], path),
    )


def _target(folder: Path) -> Target:
    def parties(name: str, column: str) -> dict[str, Party]:
        rows = tables.read_table(folder / name)
        return {key(r[column]): Party(r[column], r["name"], r["default_department"]) for r in rows}

    profiles = tables.read_table(folder / tables.POSTING_PROFILES)
    return Target(
        main_accounts={key(r["main_account"]): r["main_account"] for r in tables.read_table(folder / tables.MAIN_ACCOUNTS)},
        departments={
            key(r["department"]): r["department"]
            for r in tables.read_table(folder / tables.DEPARTMENTS)
            if key(r["active"]) == "yes"
        },
        customers=parties(tables.CUSTOMERS, "customer"),
        vendors=parties(tables.VENDORS, "vendor"),
        posting_profiles={
            (_choice(r["party_type"], PARTY_TYPES, folder), key(r["posting_profile"])): r["control_account"]
            for r in profiles
        },
    )


def _choice(text: str, allowed: tuple[str, ...], path: Path) -> str:
    for value in allowed:
        if key(text) == key(value):
            return value
    raise LoadError(f"{path.name}: '{text}' is not one of {', '.join(allowed)}")


def _decimal(text: str, path: Path) -> Decimal:
    try:
        value = Decimal(text)
    except InvalidOperation as error:
        raise LoadError(f"{path.name}: '{text}' is not a number") from error
    if not value.is_finite():
        raise LoadError(f"{path.name}: '{text}' is not a number")
    return value


def _money(text: str, path: Path) -> Decimal:
    """A blank amount is zero. More than two decimals is refused, not rounded."""
    value = _decimal(text or "0", path)
    if value.as_tuple().exponent < -2:
        raise LoadError(f"{path.name}: amount '{text}' has more than two decimals")
    return value
