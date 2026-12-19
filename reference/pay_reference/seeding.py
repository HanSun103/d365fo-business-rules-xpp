"""Seed cases into a data folder and score a calculation against them.

Every case is written down at the moment it is injected, with the code it should cause.
The record never comes from the checks, so comparing the two is a real test of them.
"""

from __future__ import annotations

import copy
from datetime import date, timedelta
from pathlib import Path

from obm_reference.tables import write_table

from . import files
from .model import PayLine

RECORD_FIELDS = ["line_number", "employee", "code", "change"]


class Seeder:
    def __init__(self, content: dict):
        self.content = copy.deepcopy(content)
        self.records: list[dict] = []

    def expect(self, line_number, employee: str, codes: str, change: str) -> None:
        for code in codes.split(";"):
            self.records.append({"line_number": str(line_number), "employee": employee, "code": code, "change": change})

    def line(self, line_number) -> dict:
        return next(r for r in self.content[files.EMPLOYEES] if r["line_number"] == str(line_number))

    def edit_line(self, line_number, codes: str, because: str = "", **fields) -> None:
        """Edit one employee row. `because` is another edit that the codes also need."""
        row = self.line(line_number)
        self.expect(line_number, row["employee"], codes, "; ".join(filter(None, (because, _edit(row, fields)))))

    def copy_line(self, line_number, **fields) -> None:
        """The same employee on a second line: P02 on both."""
        row = self.line(line_number)
        new = {**row, "line_number": str(len(self.content[files.EMPLOYEES]) + 1), **fields}
        self.content[files.EMPLOYEES].append(new)
        self.expect(new["line_number"], new["employee"], "P02", f"copy of line {line_number}")
        self.expect(line_number, row["employee"], "P02", f"unchanged; line {new['line_number']} is the same employee")

    def approved_amount(self, line_number) -> str:
        return self._approved(line_number)["amount"]

    def edit_approved(self, line_number, codes: str, amount: str, because: str = "") -> None:
        row = self._approved(line_number)
        change = "approved file: " + _edit(row, {"amount": amount})
        self.expect(line_number, row["employee"], codes, "; ".join(filter(None, (because, change))))

    def remove_approved(self, line_number) -> None:
        row = self._approved(line_number)
        self.content[files.APPROVED_PAY].remove(row)
        self.expect(line_number, row["employee"], "P07", f"approved file: row of {row['amount']} removed")

    def add_approved(self, employee: str, amount: str) -> None:
        self.content[files.APPROVED_PAY].append({"employee": employee, "amount": amount})
        self.expect("", employee, "P09", f"approved file: {amount} added for someone who is not in the run")

    def end_rule(self, rule: str, valid_to: str, new_rate: str | None = None) -> str:
        """End a rule, and start its successor the day after `valid_to` if a new rate is given."""
        row = next(r for r in self.content[files.RULES] if r["rule"] == rule)
        change = f"rule {rule}: " + _edit(row, {"valid_to": valid_to})
        if new_rate:
            next_day = (date.fromisoformat(valid_to) + timedelta(days=1)).isoformat()
            new = {**row, "rule": f"{rule}-B", "hourly_rate": new_rate, "valid_from": next_day, "valid_to": ""}
            change += "; " + self.add_rule(new)
        return change

    def add_rule(self, row: dict) -> str:
        self.content[files.RULES].append(row)
        scope = " ".join(filter(None, (row["role"], row["level"], row["department"])))
        return f"new rule {row['rule']} for {scope} at {row['hourly_rate']} from {row['valid_from']}"

    def write(self, folder: Path) -> None:
        files.write_folder(folder, self.content)
        write_table(folder / files.SEEDED_CASES, self.records, RECORD_FIELDS)

    def _approved(self, line_number) -> dict:
        employee = self.line(line_number)["employee"]
        return next(r for r in self.content[files.APPROVED_PAY] if r["employee"] == employee)


def _edit(row: dict, fields: dict[str, str]) -> str:
    change = "; ".join(f"{name} '{row[name]}' -> '{value}'" for name, value in fields.items())
    row.update(fields)
    return change


def score(lines: list[PayLine], seeded: list[dict]) -> dict:
    """Compare findings with the seeded record: caught, missed, and not seeded at all."""
    expected = {(r["line_number"], r["employee"], r["code"]) for r in seeded}
    found = {(str(l.line_number or ""), l.employee, code) for l in lines for code in l.codes}
    return {
        "seeded": len(expected),
        "caught": len(expected & found),
        "missed": sorted(expected - found),
        "false_alarms": sorted(found - expected),
    }
