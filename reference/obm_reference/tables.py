"""CSV reading and writing. Files are UTF-8 with LF line endings."""

from __future__ import annotations

import csv
from pathlib import Path

ACCOUNT_MAP = "account_map.csv"
RATES = "cutover_rates.csv"
TRIAL_BALANCE = "trial_balance.csv"
OPEN_ITEMS = "open_items.csv"
SETTINGS = "batch.json"
MAIN_ACCOUNTS = "target/main_accounts.csv"
DEPARTMENTS = "target/departments.csv"
CUSTOMERS = "target/customers.csv"
VENDORS = "target/vendors.csv"
POSTING_PROFILES = "target/posting_profiles.csv"
SEEDED_DEFECTS = "seeded_defects.csv"


class LoadError(ValueError):
    """The file cannot be read as data at all. Not a business rule."""


def read_table(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if any(None in row for row in rows):
        raise LoadError(f"{path.name}: a row has more values than the header has columns")
    return [{name: (value or "").strip() for name, value in row.items()} for row in rows]


def write_table(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or (list(rows[0]) if rows else [])
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

DATA_FILES = [
    ACCOUNT_MAP, RATES, TRIAL_BALANCE, OPEN_ITEMS,
    MAIN_ACCOUNTS, DEPARTMENTS, CUSTOMERS, VENDORS, POSTING_PROFILES,
]


def read_folder(folder: Path) -> dict:
    """Every data file as rows of text, plus the settings file as text."""
    content: dict = {name: read_table(folder / name) for name in DATA_FILES}
    content[SETTINGS] = (folder / SETTINGS).read_text(encoding="utf-8")
    return content


def write_folder(folder: Path, content: dict) -> None:
    for name in DATA_FILES:
        write_table(folder / name, content[name])
    (folder / SETTINGS).write_text(content[SETTINGS], encoding="utf-8", newline="\n")
