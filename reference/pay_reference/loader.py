"""Read a data folder into PayData.

Structural problems (unreadable number, a code that must be unique used twice, rules
with overlapping dates) stop the load with a LoadError. They are not line checks: the
import refuses such a file before any pay is calculated.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from obm_reference.model import key
from obm_reference.tables import LoadError, read_table

from . import files
from .model import ApprovedPay, Employee, PayData, PayRule, Settings, TitleEntry, title_key
from .rules import overlapping_pair


def load_run(folder: Path | str) -> PayData:
    folder = Path(folder)
    employees = [_employee(row) for row in read_table(folder / files.EMPLOYEES)]
    _unique(files.EMPLOYEES, (e.line_number for e in employees))
    return PayData(
        settings=_settings(folder / files.SETTINGS),
        title_map=_title_map(read_table(folder / files.TITLE_MAP)),
        rules=_rules(read_table(folder / files.RULES)),
        employees=employees,
        approved=_approved(read_table(folder / files.APPROVED_PAY)),
    )


def _settings(path: Path) -> Settings:
    raw = json.loads(path.read_text(encoding="utf-8"))
    for name in ("period_start", "period_end"):
        raw[name] = date.fromisoformat(raw[name])
    if raw["period_end"] < raw["period_start"]:
        raise LoadError(f"{path.name}: the period ends before it starts")
    return Settings(**raw)


def _title_map(rows: list[dict[str, str]]) -> dict[str, TitleEntry]:
    entries = []
    for row in rows:
        if not all(row.values()):
            raise LoadError(f"{files.TITLE_MAP}: '{row['raw_title']}' needs a title, a role and who approved it when")
        entries.append(TitleEntry(row["raw_title"], row["role"], row["approved_by"], parse_time(row["approved_at"])))
    _unique(files.TITLE_MAP, (title_key(e.raw_title) for e in entries))
    return {title_key(e.raw_title): e for e in entries}


def _rules(rows: list[dict[str, str]]) -> list[PayRule]:
    rules = [
        PayRule(
            rule=row["rule"],
            role=row["role"],
            level=row["level"],
            department=row["department"],
            rate=parse_number(row["hourly_rate"]),
            valid_from=_day(row["valid_from"]),
            valid_to=_day(row["valid_to"]) if row["valid_to"] else None,
        )
        for row in rows
    ]
    for rule in rules:
        if not rule.role or rule.rate <= 0 or (rule.valid_to and rule.valid_to < rule.valid_from):
            raise LoadError(f"{files.RULES}: rule {rule.rule} needs a role, a rate above zero and an end after its start")
    _unique(files.RULES, (key(r.rule) for r in rules))
    if pair := overlapping_pair(rules):
        raise LoadError(f"{files.RULES}: rules {pair[0].rule} and {pair[1].rule} have the same scope and overlapping dates")
    return rules


def _employee(row: dict[str, str]) -> Employee:
    return Employee(
        line_number=int(row["line_number"]),
        employee=row["employee"],
        raw_title=row["raw_title"],
        level=row["level"],
        department=row["department"],
        hours=parse_number(row["hours"]),
    )


def _approved(rows: list[dict[str, str]]) -> dict[str, ApprovedPay]:
    _unique(files.APPROVED_PAY, (key(row["employee"]) for row in rows))
    return {key(row["employee"]): ApprovedPay(row["employee"], parse_money(row["amount"])) for row in rows}


def _unique(name: str, values) -> None:
    seen = set()
    for value in values:
        if value in seen:
            raise LoadError(f"{name}: '{value}' is used more than once")
        seen.add(value)


def _day(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as error:
        raise LoadError(f"'{text}' is not a date") from error


def parse_time(text: str) -> datetime:
    try:
        return datetime.fromisoformat(text)
    except ValueError as error:
        raise LoadError(f"'{text}' is not a date and time") from error


def parse_number(text: str) -> Decimal:
    try:
        value = Decimal(text)
    except InvalidOperation as error:
        raise LoadError(f"'{text}' is not a number") from error
    if not value.is_finite():
        raise LoadError(f"'{text}' is not a number")
    return value


def parse_money(text: str) -> Decimal:
    """More than two decimals is refused, not rounded."""
    value = parse_number(text)
    if value.as_tuple().exponent < -2:
        raise LoadError(f"amount '{text}' has more than two decimals")
    return value
