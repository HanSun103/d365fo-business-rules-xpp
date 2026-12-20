"""Pay one week from settled facts. The notes are never read here.

This is the answer key: it applies the same rules as the written policy
(skill/northlake-hourly-pay/SKILL.md) to the facts a case was built from.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

OVERTIME_AFTER = Decimal(44)
OVERTIME = Decimal("1.5")
ACTING_SHIFTS = 3
ACTING_LIMIT = Decimal("1.15")
CALL_IN_HOURS = Decimal(4)
NIGHT, TRAINER = Decimal("1.75"), Decimal("1.20")

# (role, rate, valid from)
RATES = [
    ("Material handler", "21.90", date(2026, 1, 5)), ("Material handler", "22.60", date(2027, 3, 3)),
    ("Shipper-receiver", "22.45", date(2026, 1, 5)), ("Office clerk", "23.60", date(2026, 1, 5)),
    ("Storekeeper", "24.35", date(2026, 1, 5)), ("Customer service rep", "24.90", date(2026, 1, 5)),
    ("Inventory clerk", "25.15", date(2026, 1, 5)), ("Machine operator", "26.40", date(2026, 1, 5)),
    ("Delivery driver", "28.85", date(2026, 1, 5)), ("Delivery driver", "29.70", date(2027, 3, 1)),
    ("Logistics coordinator", "31.20", date(2026, 1, 5)), ("Maintenance technician", "34.20", date(2026, 1, 5)),
    ("Maintenance technician", "35.10", date(2027, 2, 11)), ("Warehouse supervisor", "35.50", date(2026, 1, 5)),
    ("Purchasing agent", "37.40", date(2026, 1, 5)),
]


def cents(amount: Decimal) -> Decimal:
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def role_rate(role: str, day: date) -> Decimal:
    return Decimal(max((start, rate) for name, rate, start in RATES if name == role and start <= day)[1])


@dataclass
class Facts:
    role: str
    file_rate: Decimal
    monday: date
    hours: list[Decimal]  # Monday to Sunday
    asked_to_move: bool = False
    covered_role: str = ""
    covered_days: tuple[int, ...] = ()  # 0 = Monday
    covered_before: int = 0  # shifts covered in a row directly before this week
    call_in_day: int | None = None
    night_days: tuple[int, ...] = ()
    training_days: tuple[int, ...] = ()
    refer: str = ""  # why a person must decide


def acting_days(facts: Facts) -> set[int]:
    """Covered shifts that belong to a row of three or more. Days off do not break the row."""
    worked = [d for d in range(7) if facts.hours[d] > 0]
    rows, row, before = set(), [], facts.covered_before
    for day in [*worked, None]:
        if day in facts.covered_days:
            row.append(day)
            continue
        if len(row) + before >= ACTING_SHIFTS:
            rows |= set(row)
        row, before = [], 0
    return rows


def register(facts: Facts) -> list[tuple[str, Decimal, Decimal]]:
    """The week as a payroll register shows it: (earning code, hours, amount per hour)."""
    own = role_rate(facts.role, facts.monday)
    if not facts.asked_to_move:
        own = max(own, facts.file_rate)
    acting = own
    if facts.covered_role:
        acting = max(own, min(role_rate(facts.covered_role, facts.monday), cents(own * ACTING_LIMIT)))
    paid_as_acting = acting_days(facts)

    parts: dict[tuple[str, Decimal], Decimal] = {}

    def add(code: str, hours: Decimal, per_hour: Decimal) -> None:
        if hours:
            parts[code, per_hour] = parts.get((code, per_hour), Decimal(0)) + hours

    overtime_left = max(sum(facts.hours) - OVERTIME_AFTER, Decimal(0))
    for day in reversed(range(7)):
        hours = facts.hours[day]
        extra = min(hours, overtime_left)
        overtime_left -= extra
        is_acting = day in paid_as_acting and acting > own
        rate = acting if is_acting else own
        add("ACT" if is_acting else "REG", hours - extra, rate)
        add("OT1.5", extra, rate * OVERTIME)
        if day in facts.night_days:
            add("NIGHT", hours, NIGHT)
        elif day in facts.training_days:
            add("TRAIN", hours, TRAINER)
    if facts.call_in_day is not None:
        add("CALLIN", max(CALL_IN_HOURS - facts.hours[facts.call_in_day], Decimal(0)), own)
    order = ["REG", "ACT", "OT1.5", "CALLIN", "NIGHT", "TRAIN"]
    return sorted(((code, hours, rate) for (code, rate), hours in parts.items()), key=lambda p: (order.index(p[0]), p[2]))


def total(facts: Facts) -> Decimal | None:
    """The week's pay, or None when a person must decide."""
    if facts.refer:
        return None
    return cents(sum((hours * rate for _, hours, rate in register(facts)), Decimal(0)))


def sunday(facts: Facts) -> date:
    return facts.monday + timedelta(days=6)
