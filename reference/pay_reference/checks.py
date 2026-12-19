"""Calculate and check every line (section 4)."""

from __future__ import annotations

from collections import Counter

from obm_reference.model import key, round_money

from .model import Employee, PayData, PayLine, title_key
from .rules import best_rules


def calculate_lines(data: PayData) -> list[PayLine]:
    """One line per employee row in line order, then one per approved amount nobody claims (P09)."""
    copies = Counter(key(e.employee) for e in data.employees)
    lines = [_check(e, data, copies) for e in sorted(data.employees, key=lambda e: e.line_number)]
    unclaimed = sorted(code for code in data.approved if code not in copies)
    return lines + [
        PayLine(None, data.approved[code].employee, approved=data.approved[code].amount, codes=("P09",))
        for code in unclaimed
    ]


def _check(row: Employee, data: PayData, copies: Counter) -> PayLine:
    entry = data.title_map.get(title_key(row.raw_title)) if row.raw_title.strip() else None
    best, at_start = [], []
    if entry:
        where = (data.rules, entry.role, row.level, row.department)
        best = best_rules(*where, data.settings.period_end)
        at_start = best_rules(*where, data.settings.period_start)
    rule = best[0] if len(best) == 1 and row.hours > 0 else None
    calculated = round_money(row.hours * rule.rate) if rule else None
    in_file = data.approved.get(key(row.employee))

    found = {
        "P01": entry is None,
        "P02": copies[key(row.employee)] > 1,
        "P03": entry is not None and not best,
        "P04": len(best) > 1,
        "P05": len(best) == 1 and at_start != best,
        "P06": row.hours <= 0,
        "P07": in_file is None,
        "P08": rule is not None and in_file is not None and calculated != in_file.amount,
    }
    return PayLine(
        line_number=row.line_number,
        employee=row.employee,
        raw_title=row.raw_title,
        level=row.level,
        department=row.department,
        hours=row.hours,
        role=entry.role if entry else "",
        rule=rule,
        calculated=calculated,
        approved=in_file.amount if in_file else None,
        codes=tuple(code for code, applies in found.items() if applies),
    )
