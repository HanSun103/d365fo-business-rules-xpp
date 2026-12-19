"""The files of a pay run, as rows of text."""

from __future__ import annotations

from pathlib import Path

from obm_reference.tables import read_table, write_table

SETTINGS = "run.json"
TITLE_MAP = "title_map.csv"
RULES = "pay_rules.csv"
EMPLOYEES = "employees.csv"
APPROVED_PAY = "approved_pay.csv"
SEEDED_CASES = "seeded_cases.csv"
SUGGESTIONS = "suggestions.csv"
DECISIONS = "decisions.csv"

FIELDS = {
    TITLE_MAP: ["raw_title", "role", "approved_by", "approved_at"],
    RULES: ["rule", "role", "level", "department", "hourly_rate", "valid_from", "valid_to"],
    EMPLOYEES: ["line_number", "employee", "raw_title", "level", "department", "hours"],
    APPROVED_PAY: ["employee", "amount"],
}


def read_folder(folder: Path) -> dict:
    """Every data file as rows of text, plus the run settings as text."""
    content: dict = {name: read_table(folder / name) for name in FIELDS}
    content[SETTINGS] = (folder / SETTINGS).read_text(encoding="utf-8")
    return content


def write_folder(folder: Path, content: dict) -> None:
    for name, fields in FIELDS.items():
        write_table(folder / name, content[name], fields)
    (folder / SETTINGS).write_text(content[SETTINGS], encoding="utf-8", newline="\n")
