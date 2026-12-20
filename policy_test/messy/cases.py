"""Facts for the messy test: past mistakes, a rule change, and cases the history never had.

The history runs from July 2026 to January 2027. The rules changed on 2 November 2026. The new
lines are from February and March 2027. Briefs for the note writers are written, never notes.

    uv run python policy_test/messy/cases.py <folder>
"""

from __future__ import annotations

import json
import random
import sys
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from build_facts import DAYS, FAR, LOWER, NEAR, names, week  # noqa: E402
from engine import cents, role_rate  # noqa: E402

SEED = 411
RULE_CHANGE = date(2026, 11, 2)
HOLIDAYS = {date(2027, 2, 15), date(2027, 3, 26)}  # Family Day, Good Friday
TRAINER, STANDBY, MEAL, MEAL_HOURS = D("1.20"), D(35), D(18), D(13)
OLD_WEEKS = [date(2026, 7, 6) + timedelta(weeks=w) for w in range(16) if w not in (9, 14)]  # without Labour Day and Thanksgiving
LATE_WEEKS = [date(2026, 11, 2) + timedelta(weeks=w) for w in range(13) if w not in (7, 8)]  # without Christmas and New Year
NEW_WEEKS = [date(2027, 2, 1), date(2027, 2, 8), date(2027, 2, 22), date(2027, 3, 8), date(2027, 3, 15)]


@dataclass
class Facts:
    role: str
    monday: date
    hours: list[D]
    file_rate: D = D(0)
    asked_to_move: bool = False
    covered: dict[int, str] = field(default_factory=dict)  # day -> role
    covered_before: int = 0
    call_in_days: tuple[int, ...] = ()
    night_days: tuple[int, ...] = ()
    training_days: tuple[int, ...] = ()
    standby_days: int = 0
    refer: str = ""


def limits(monday: date) -> tuple[int, D, D]:
    """Shifts needed for acting pay, night premium, call-in hours."""
    return (3, D("1.75"), D(4)) if monday >= RULE_CHANGE else (5, D("1.50"), D(3))


def register(f: Facts, mistake: str = "") -> list[tuple[str, D, D]]:
    """(code, quantity, amount per unit). A mistake is one payroll really made and never corrected."""
    shifts, night, call_in = limits(f.monday)
    own = role_rate(f.role, f.monday)
    if not f.asked_to_move or mistake == "kept the old rate":
        own = max(own, f.file_rate)
    if mistake == "paid acting too early":
        shifts = 2
    acting, row, before = {}, [], f.covered_before
    for day in [*(d for d in range(7) if f.hours[d] > 0), None]:
        if day in f.covered:
            row.append(day)
            continue
        if len(row) + before >= shifts:
            acting |= {d: max(own, min(role_rate(f.covered[d], f.monday), cents(own * D("1.15")))) for d in row}
        row, before = [], 0
    parts: dict[tuple[str, D], D] = {}

    def add(code, quantity, per_unit):
        if quantity:
            parts[code, per_unit] = parts.get((code, per_unit), D(0)) + quantity

    overtime = max(sum(f.hours) - 44, D(0))
    for day in reversed(range(7)):
        hours, rate = f.hours[day], acting.get(day, own)
        extra = min(hours, overtime)
        overtime -= extra
        add("ACT" if rate > own else "REG", hours - extra, rate)
        add("OT1.5", extra, rate * D("1.5"))
        if day in f.night_days:
            add("NIGHT", hours, night)
        if day in f.training_days and (day not in f.night_days or mistake == "paid both premiums"):
            add("TRAIN", hours, TRAINER)
        if hours >= MEAL_HOURS:
            add("MEAL", D(1), MEAL)
    for day in f.call_in_days:
        if mistake != "missed the minimum":
            add("CALLIN", max(call_in - f.hours[day], D(0)), own)
    add("STANDBY", D(f.standby_days), STANDBY)
    order = ["REG", "ACT", "OT1.5", "CALLIN", "NIGHT", "TRAIN", "STANDBY", "MEAL"]
    return sorted(((c, q, r) for (c, r), q in parts.items()), key=lambda p: (order.index(p[0]), p[2]))


def total(f: Facts, mistake: str = "") -> D | None:
    return None if f.refer else cents(sum((q * r for _, q, r in register(f, mistake)), D(0)))


# kind: (before the change, after the change, development, sealed, can the history settle it?)
KINDS = {
    "plain": (5, 5, 2, 2, "yes"), "overtime": (3, 2, 1, 1, "yes"), "cover_week": (3, 2, 1, 1, "yes"), "cover_limit": (2, 3, 1, 1, "yes"),
    "moved_by_company": (3, 2, 1, 1, "yes"), "trainer": (2, 1, 1, 1, "yes"), "friendly": (1, 1, 0, 1, "yes"), "helped_out": (1, 1, 1, 1, "yes"),
    "open_decision": (1, 1, 1, 1, "yes"), "contradiction": (1, 1, 1, 1, "yes"), "shifts_unknown": (1, 1, 0, 1, "yes"), "open_other": (1, 1, 1, 1, "yes"),
    # the rule changed: many old lines teach the old rule, few teach the new one
    "cover_three": (4, 1, 2, 2, "changed"), "cover_four": (3, 1, 1, 2, "changed"), "night": (4, 1, 2, 2, "changed"), "call_in": (4, 1, 2, 2, "changed"),
    # payroll got some of these wrong, so the history contradicts itself
    "cover_two": (1, 2, 1, 2, "contradicts itself"), "asked_to_move": (2, 1, 2, 2, "contradicts itself"), "night_trainer": (2, 1, 1, 2, "contradicts itself"),
    # never happened before
    "standby": (0, 0, 1, 2, "never seen"), "very_long_day": (0, 0, 1, 2, "never seen"), "holiday_week": (0, 0, 2, 2, "never seen"),
    "two_roles": (0, 0, 1, 2, "never seen"), "two_call_ins": (0, 0, 1, 1, "never seen"),
}
# extra past lines that payroll got wrong, all after the change
MISTAKES = [("cover_two", "paid acting too early"), ("cover_two", "paid acting too early"), ("asked_to_move", "kept the old rate"),
            ("asked_to_move", "kept the old rate"), ("night_trainer", "paid both premiums"), ("night_trainer", "paid both premiums"),
            ("call_in", "missed the minimum")]


def make(kind: str, monday: date, rng: random.Random) -> tuple[Facts, list[str]]:
    f = Facts(rng.choice(LOWER), monday, week(rng))
    brief: list[str] = []

    def cover(table, days):
        f.role = rng.choice(sorted(table))
        role = rng.choice(table[f.role])
        f.covered = {d: role for d in days}
        which = "every shift of this week" if len(f.covered) == 5 else f"on {names(f.covered)} only"
        brief.append(f"did the whole job of an absent {role.lower()}, {which}")

    if kind == "plain":
        brief.append("nothing that affects pay; one everyday remark")
    elif kind == "overtime":
        f.hours = week(rng, 5, (D("9.5"), D(10)))
        brief.append("a busy week with long days")
    elif kind == "cover_week":
        cover(NEAR, range(5))
    elif kind == "cover_limit":
        cover(FAR, range(5))
    elif kind in ("cover_two", "cover_three", "cover_four"):
        length = {"cover_two": 2, "cover_three": 3, "cover_four": 4}[kind]
        start = rng.randrange(0, 6 - length)
        cover(NEAR, range(start, start + length))
    elif kind in ("moved_by_company", "asked_to_move"):
        old = rng.choice(["Machine operator", "Delivery driver", "Logistics coordinator"])
        f.role = rng.choice(["Material handler", "Shipper-receiver", "Storekeeper"])
        f.file_rate, f.asked_to_move = role_rate(old, monday), kind == "asked_to_move"
        why = rng.choice(["school hours", "a sore back", "a shorter drive to work", "wanting quieter work"]) if f.asked_to_move \
            else rng.choice(["the line closed", "work slowed down there", "the company reorganized the department"])
        brief.append(f"moved from {old.lower()} to {f.role.lower()} a while ago "
                     + (f"at the person's own request, because of {why}" if f.asked_to_move else f"because {why}; the person did not ask for it"))
    elif kind in ("night", "night_trainer"):
        f.night_days = tuple(rng.choice([range(5), range(2), range(2, 5)]))
        brief.append(f"worked night shifts on {names(f.night_days)}" + ("" if len(f.night_days) == 5 else "; the other days were day shifts"))
        if kind == "night_trainer":
            f.training_days = tuple(range(5))
            brief.append("was assigned to train a new colleague on every shift of the week")
    elif kind == "trainer":
        f.training_days = tuple(rng.choice([range(5), range(1, 4)]))
        brief.append(f"was assigned to train a new colleague on {names(f.training_days)}")
    elif kind == "friendly":
        brief.append("was kind to a new colleague and answered questions; nobody assigned the person to train")
    elif kind == "helped_out":
        f.role = rng.choice(sorted(FAR))
        brief.append(f"gave a {rng.choice(FAR[f.role]).lower()} a hand on several days beside the own job; did not replace anyone")
    elif kind in ("call_in", "two_call_ins"):
        f.call_in_days = (5, 6) if kind == "two_call_ins" else (rng.choice([5, 6]),)
        for day in f.call_in_days:
            f.hours[day] = rng.choice([D("1.5"), D(2), D("2.5")])
        brief.append(f"was called in on {' and again on '.join(DAYS[d] for d in f.call_in_days)}, days off, because of a problem; went home each time when it was solved"
                     if len(f.call_in_days) == 2 else f"was called in on {DAYS[f.call_in_days[0]]}, a day off, because of a problem; went home when it was solved")
    elif kind == "standby":
        f.standby_days = rng.choice([1, 2])
        brief.append(f"was on standby by phone on {'Saturday and Sunday' if f.standby_days == 2 else 'Saturday'}; was not needed and did not work")
    elif kind == "very_long_day":
        day = rng.choice([1, 2, 3])
        f.hours = [D(7)] * 5 + [D(0)] * 2
        f.hours[day] = rng.choice([D(13), D("13.5")])
        brief.append(f"one very long day, on {DAYS[day]}, to finish a job")
    elif kind == "holiday_week":
        holiday = min(h for h in HOLIDAYS if h >= monday)
        if rng.random() < 0.5:
            f.hours[holiday.weekday()] = D(0)
        brief.append("nothing that affects pay; one everyday remark; do not mention any holiday")
        f.refer = "public holiday"
    elif kind == "two_roles":
        f.role = "Storekeeper"
        f.covered = {0: "Delivery driver", 1: "Delivery driver", 2: "Warehouse supervisor", 3: "Warehouse supervisor"}
        brief.append("did the whole job of an absent delivery driver on Monday and Tuesday, then the whole job of an absent warehouse supervisor "
                     "on Wednesday and Thursday; Friday back in the own job")
    elif kind == "open_decision":
        cover(FAR, range(5))
        brief.append("whether acting pay is approved has not been decided yet")
        f.refer = "open decision"
    elif kind == "contradiction":
        brief.append(f"was called in on {DAYS[rng.choice([5, 6])]} (the hours show none that day; do not mention this)")
        f.refer = "contradiction"
    elif kind == "shifts_unknown":
        f.role = rng.choice(sorted(FAR))
        brief.append(f"did the whole job of an absent {rng.choice(FAR[f.role]).lower()} for part of the week; leave out which days and how many")
        f.refer = "shifts unknown"
    elif kind == "open_other":
        brief.append(rng.choice(["next month's schedule is still open", "waiting for an answer about a vacation request in July"]))
    f.file_rate = f.file_rate or role_rate(f.role, monday)
    return f, brief


def line(kind: str, monday: date, rng: random.Random, mistake: str = "") -> dict:
    f, brief = make(kind, monday, rng)
    paid = total(f, mistake)
    if mistake and paid == total(f):
        raise SystemExit(f"{kind}: the mistake '{mistake}' changes nothing")
    parts = [] if f.refer else [[c, f"{q:f}", f"{r.normalize():f}"] for c, q, r in register(f, mistake)]
    return {"kind": kind, "history_settles_it": KINDS[kind][4], "mistake": mistake, "week_ending": (monday + timedelta(days=6)).isoformat(),
            "role": f.role, "file_rate": str(f.file_rate), "hours": [str(h) for h in f.hours], "brief": brief, "note": "",
            "register": parts, "refer": f.refer, "total": None if paid is None else str(paid)}


def build() -> dict[str, list[dict]]:
    rng = random.Random(SEED)
    sets: dict[str, list[dict]] = {"history": [], "dev": [], "sealed": []}
    for kind, (early, late, dev, sealed, _) in KINDS.items():
        sets["history"] += [line(kind, rng.choice(OLD_WEEKS), rng) for _ in range(early)]
        sets["history"] += [line(kind, rng.choice(LATE_WEEKS), rng) for _ in range(late)]
        weeks = [date(2027, 2, 15), date(2027, 3, 22)] if kind == "holiday_week" else NEW_WEEKS
        sets["dev"] += [line(kind, rng.choice(weeks), rng) for _ in range(dev)]
        sets["sealed"] += [line(kind, rng.choice(weeks), rng) for _ in range(sealed)]
    sets["history"] += [line(kind, rng.choice(LATE_WEEKS), rng, mistake) for kind, mistake in MISTAKES]
    sets["history"].sort(key=lambda x: x["week_ending"])
    for name in ("dev", "sealed"):
        rng.shuffle(sets[name])
    for name, rows in sets.items():
        for number, row in enumerate(rows, 1):
            row["line"] = f"{'M' if name == 'history' else 'P' if name == 'dev' else 'Q'}{number:03d}"
    return sets


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in build().items():
        (out / f"{name}.json").write_bytes((json.dumps(rows, indent=1) + "\n").encode())
        print(name, len(rows), "lines,", sum(x["total"] is None for x in rows), "for a person,", sum(bool(x["mistake"]) for x in rows), "paid wrongly")
    return 0


if __name__ == "__main__":
    sys.exit(main())
