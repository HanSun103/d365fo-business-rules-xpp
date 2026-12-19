"""Seed defects into a data folder and score a validation run against them.

Every defect is written down at the moment it is injected, with the finding it
should cause. The record never comes from the validator, so comparing the two
is a real test of the validator.
"""

from __future__ import annotations

import copy
from pathlib import Path

from . import tables
from .validation import Validation

FIELDS = ["file", "line_number", "code", "change"]
KEY_FIELD = {tables.ACCOUNT_MAP: "legacy_account", tables.TRIAL_BALANCE: "line_number", tables.OPEN_ITEMS: "line_number"}
SHORT_NAME = {tables.TRIAL_BALANCE: "trial_balance", tables.OPEN_ITEMS: "open_items"}


class Seeder:
    def __init__(self, content: dict):
        self.content = copy.deepcopy(content)
        self.records: list[dict] = []

    def row(self, file: str, row_key) -> dict:
        return next(r for r in self.content[file] if r[KEY_FIELD[file]] == str(row_key))

    def change(self, file: str, row_key, **fields) -> str:
        """Edit a row and return a description of the edit."""
        row = self.row(file, row_key)
        parts = []
        for name, value in fields.items():
            parts.append(f"{name} '{row[name]}' -> '{value}'")
            row[name] = str(value)
        return "; ".join(parts)

    def expect(self, file: str, line_number, codes: str, change: str) -> None:
        for code in codes.split(";"):
            self.records.append(
                {"file": SHORT_NAME[file], "line_number": str(line_number), "code": code, "change": change}
            )

    def seed(self, file: str, line_number, codes: str, **fields) -> None:
        """Edit one row and expect the given codes on that same row."""
        self.expect(file, line_number, codes, self.change(file, line_number, **fields))

    def seed_map(self, legacy_account: str, code: str, **fields) -> None:
        """Edit the account map and expect the code on every trial balance row of that account."""
        change = f"account map {legacy_account}: " + self.change(tables.ACCOUNT_MAP, legacy_account, **fields)
        for row in self.content[tables.TRIAL_BALANCE]:
            if row["legacy_account"] == legacy_account:
                self.expect(tables.TRIAL_BALANCE, row["line_number"], code, change)

    def write(self, folder: Path) -> None:
        if any(not r["code"].startswith("B") for r in self.records) and not any(r["code"] == "B01" for r in self.records):
            self.records.append({"file": "batch", "line_number": "", "code": "B01", "change": "follows from the rejected rows"})
        tables.write_folder(folder, self.content)
        tables.write_table(folder / tables.SEEDED_DEFECTS, self.records, FIELDS)


def score(validation: Validation, seeded: list[dict]) -> dict:
    """Compare findings with the seeded record: caught, missed, and not seeded at all."""
    expected = {_finding(r["file"], r["line_number"], r["code"]) for r in seeded}
    found = {_finding("batch", "", gate) for gate in validation.gates}
    for file, results in (("trial_balance", validation.trial_balance), ("open_items", validation.open_items)):
        found |= {_finding(file, r.line_number, code) for r in results for code in r.codes}
    return {
        "seeded": len(expected),
        "caught": len(expected & found),
        "missed": sorted(expected - found),
        "false_positives": sorted(found - expected),
    }


def _finding(file: str, line_number, code: str) -> tuple[str, str, str]:
    # A gate belongs to the batch, wherever the edit that causes it was made.
    return ("batch", "", code) if code.startswith("B") else (file, str(line_number), code)
