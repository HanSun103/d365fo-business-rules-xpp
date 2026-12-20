"""Facts for round two: title levels, rules that meet, busier weeks, more mistakes in the history.

The answer key works on these facts. Briefs are written for the note writers, never notes.

    uv run python policy_test/messy/cases2.py <folder>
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

from build_facts import DAYS, FAR, LOWER, NEAR, names  # noqa: E402
from cases import LATE_WEEKS, OLD_WEEKS, RULE_CHANGE  # noqa: E402
from engine import cents, role_rate  # noqa: E402

SEED = 90210
LEVEL = {"Junior": D("-1.00"), "Standard": D(0), "Senior": D("1.50"), "Lead hand": D("2.75")}
TRAINER, SUNDAY = D("1.20"), D("2.50")
NEW_WEEKS = [date(2027, 2, 1), date(2027, 2, 8), date(2027, 2, 22), date(2027, 3, 8), date(2027, 3, 15)]


@dataclass
class Facts:
    role: str
    level: str
    monday: date
    hours: list[D]
    file_rate: D = D(0)
    wanted_move: bool = False
    covered: dict[int, str] = field(default_factory=dict)
    covered_before: int = 0
    call_in_days: tuple[int, ...] = ()
    night_days: tuple[int, ...] = ()
    training_days: tuple[int, ...] = ()
    extras: list[tuple[str, D, D]] = field(default_factory=list)  # fixed amounts
    refer: str = ""


def register(f: Facts, mistake: str = "") -> list[tuple[str, D, D]]:
    shifts, night, call_in = (3, D("1.75"), D(4)) if f.monday >= RULE_CHANGE else (5, D("1.50"), D(3))
    base = role_rate(f.role, f.monday)
    if not f.wanted_move or mistake == "kept the old rate":
        base = max(base, f.file_rate)
    own = base + LEVEL[f.level]
    if mistake == "paid acting too early":
        shifts = 2
    acting, row, before = {}, [], f.covered_before
    for day in [*(d for d in range(7) if f.hours[d] > 0), None]:
        if day in f.covered:
            row.append(day)
            continue
        if len(row) + before >= shifts:
            for d in row:
                rate = role_rate(f.covered[d], f.monday)
                if mistake != "forgot the limit":
                    rate = min(rate, cents(base * D("1.15")))
                if mistake == "added the level to acting pay":
                    rate += LEVEL[f.level]
                acting[d] = max(own, rate)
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
        premiums = [("NIGHT", night)] * (day in f.night_days) + [("TRAIN", TRAINER)] * (day in f.training_days)
        premiums += [("SUNDAY", SUNDAY)] * (day == 6 and hours > 0 and 6 not in f.call_in_days)
        for code, amount in premiums if mistake == "paid both premiums" else sorted(premiums, key=lambda p: -p[1])[:1]:
            add(code, hours, amount)
    for day in f.call_in_days:
        if mistake != "missed the minimum":
            add("CALLIN", max(call_in - f.hours[day], D(0)), own)
    for code, quantity, amount in f.extras:
        add(code, quantity, amount)
    order = ["REG", "ACT", "OT1.5", "CALLIN", "NIGHT", "SUNDAY", "TRAIN", "STANDBY", "MEAL"]
    return sorted(((c, q, r) for (c, r), q in parts.items()), key=lambda p: (order.index(p[0]), p[2]))


def total(f: Facts, mistake: str = "") -> D | None:
    return None if f.refer else cents(sum((q * r for _, q, r in register(f, mistake)), D(0)))


# kind: (before the change, after it, development, sealed, how the history treats it)
KINDS = {
    "plain": (5, 5, 1, 1, "shown"), "overtime": (3, 3, 1, 1, "shown"), "trainer": (2, 2, 0, 1, "shown"), "sunday": (2, 3, 1, 1, "shown"),
    "company_move": (3, 3, 1, 2, "shown"), "cover_week": (3, 3, 1, 1, "shown"), "busy_note": (2, 2, 2, 3, "shown"),
    "cover_three": (4, 1, 1, 1, "contradicted"), "cover_two": (2, 2, 1, 2, "contradicted"), "cover_limit": (1, 2, 1, 2, "contradicted"),
    "wanted_move": (2, 2, 1, 2, "contradicted"), "call_in": (4, 2, 1, 2, "contradicted"), "night_trainer": (2, 2, 1, 1, "contradicted"),
    "cover_level": (1, 2, 1, 2, "contradicted"),
    "cover_overtime_night": (0, 0, 1, 2, "never together"), "call_in_overtime": (0, 0, 1, 2, "never together"), "row_from_last_week": (0, 0, 1, 1, "never together"),
    "row_broken": (0, 0, 1, 1, "never together"), "level_beats_acting": (0, 0, 1, 1, "never together"), "night_sunday": (0, 0, 1, 1, "never together"),
    "rate_midweek": (0, 0, 0, 0, "never together"),  # added at the end of main
    "standby": (0, 0, 1, 1, "never seen"), "very_long_day": (0, 0, 1, 1, "never seen"), "holiday_week": (0, 0, 1, 1, "never seen"),
    "still_open": (1, 1, 1, 2, "ask"), "note_against_line": (1, 1, 1, 2, "ask"), "cannot_tell": (1, 1, 1, 2, "ask"), "open_but_harmless": (1, 1, 1, 1, "shown"),
}
# one wrong line per rule since the change, and three older ones: most lines are right, as in a real office
MISTAKES = [("cover_two", "paid acting too early", OLD_WEEKS), ("cover_limit", "forgot the limit", OLD_WEEKS), ("call_in", "missed the minimum", OLD_WEEKS)]
MISTAKES += [(kind, mistake, LATE_WEEKS[:-2]) for kind, mistake in (
    ("cover_two", "paid acting too early"), ("cover_limit", "forgot the limit"), ("wanted_move", "kept the old rate"), ("call_in", "missed the minimum"),
    ("night_trainer", "paid both premiums"), ("cover_level", "added the level to acting pay"))]
# the reasons and the odd cases of the new lines do not appear in the history or in the policy
OLD_WANTED, OLD_COMPANY = ["school hours", "a sore back", "a shorter drive"], ["the line closed", "work slowed down there"]
NEW_WANTED = ["the person applied for the opening to work with an old friend", "the person had asked for months to get away from the noise", "the person wanted to stop travelling between sites"]
NEW_COMPANY = ["a customer contract ended", "two departments were merged", "a new scanner does the old job now; the person was sad at first"]


def make(kind: str, monday: date, rng: random.Random, new: bool, turn: int) -> tuple[Facts, list[str]]:
    shift = rng.choice([D("7.5"), D(8)])
    f = Facts(rng.choice(LOWER), rng.choice(["Standard", "Standard", "Senior", "Junior"]), monday, [shift] * 5 + [D(0)] * 2)
    brief: list[str] = []

    def cover(table, days, level=None):
        f.role = rng.choice(sorted(table))
        role = rng.choice(table[f.role])
        f.covered, f.level = {d: role for d in days}, level or f.level
        brief.append(f"replaced an absent {role.lower()} completely, " + ("on every shift of this week" if len(f.covered) == 5 else f"on {names(f.covered)} only"))

    if kind in ("plain", "very_long_day", "holiday_week", "rate_midweek"):
        brief.append("one everyday remark that has nothing to do with pay")
    if kind == "overtime":
        f.hours = [rng.choice([D("9.5"), D(10)])] * 5 + [D(0)] * 2
        brief.append("a busy week")
    elif kind == "trainer":
        f.training_days = (1, 2, 3)
        brief.append(f"was given the duty to train a new colleague on {names(f.training_days)}")
    elif kind in ("sunday", "night_sunday"):
        f.hours = [D(0), D(0), shift, shift, shift, shift, shift]
        brief.append("the planned shifts ran from Wednesday to Sunday")
        if kind == "night_sunday":
            f.night_days = (5, 6)
            brief.append("Saturday and Sunday were night shifts, the rest day shifts")
    elif kind in ("company_move", "wanted_move"):
        old = rng.choice(["Machine operator", "Delivery driver", "Logistics coordinator"])
        f.role, f.wanted_move = rng.choice(["Material handler", "Shipper-receiver", "Storekeeper"]), kind == "wanted_move"
        f.file_rate = role_rate(old, date(2026, 6, 1))  # the rate at the time of the move
        why = rng.choice((NEW_WANTED if new else OLD_WANTED) if f.wanted_move else (NEW_COMPANY if new else OLD_COMPANY))
        brief.append(f"moved from {old.lower()} to {f.role.lower()} some time ago; make clear how it came about: {why}"
                     + ("" if new else "; " + ("it was the person's own request" if f.wanted_move else "the person did not ask for it")))
    elif kind == "cover_week":
        cover(NEAR, range(5), "Standard")
    elif kind in ("cover_two", "cover_three"):
        size = 2 if kind == "cover_two" else 3
        start = rng.randrange(0, 6 - size)
        cover(NEAR, range(start, start + size), "Standard")
    elif kind == "cover_limit":
        cover(FAR, range(5), "Standard")
    elif kind == "cover_level":
        cover(FAR, range(rng.choice([0, 1]), 5), rng.choice(["Senior", "Junior"]))
    elif kind == "level_beats_acting":
        f.role, f.level, f.covered = "Shipper-receiver", "Lead hand", {d: "Storekeeper" for d in range(5)}
        brief.append("replaced an absent storekeeper completely, on every shift of this week")
    elif kind == "cover_overtime_night":
        f.hours = [rng.choice([D("9.5"), D(10)])] * 5 + [D(0)] * 2
        cover(FAR, (2, 3, 4), "Senior")
        f.night_days = (3, 4)
        brief.append("Thursday and Friday were night shifts, the other days day shifts")
    elif kind in ("call_in", "call_in_overtime"):
        day = rng.choice([5, 6])
        if kind == "call_in_overtime":
            f.hours = [D(9)] * 5 + [D(0)] * 2
        f.hours[day], f.call_in_days = rng.choice([D("1.5"), D(2), D("2.5")]), (day,)
        brief.append(f"was not planned on {DAYS[day]} but was called to come in because of a problem; left when it was solved")
    elif kind == "row_from_last_week":
        cover(NEAR, (0,), "Standard")
        f.covered_before = 2
        brief[-1] = f"replaced an absent {f.covered[0].lower()} completely on Monday, as on the last two shifts of the week before; from Tuesday back in the own job"
    elif kind == "row_broken":
        cover(FAR, (0, 1, 3, 4), "Standard")
        brief.append("did the own job on Wednesday")
    elif kind == "night_trainer":
        f.night_days, f.training_days = rng.choice([(0, 1), (2, 3, 4)]), tuple(range(5))
        brief += [f"worked night shifts on {names(f.night_days)}, day shifts on the other days", "was given the duty to train a new colleague on every shift of the week"]
    elif kind == "busy_note":
        f.training_days = (0, 1)
        brief += ["was given the duty to train a new colleague on Monday and Tuesday", f"also lent a hand to the {rng.choice(['purchasing agent', 'warehouse supervisor'])} now and then, beside the own job",
                  rng.choice(["has a dentist visit planned for next month", "will get new safety shoes", "is thinking about a course in spring"])]
    elif kind == "standby":
        f.extras = [("STANDBY", D(2), D(35))]
        brief.append("had to stay reachable by phone on Saturday and Sunday in case of a problem; nothing happened")
    elif kind == "very_long_day":
        f.hours = [D(7), D(7), D("13.5"), D(7), D(7), D(0), D(0)]
        f.extras = [("MEAL", D(1), D(18))]
    elif kind == "holiday_week":
        f.refer = "public holiday"
        brief.append("do not mention any holiday")
    elif kind == "still_open":
        cover(FAR, range(5))
        brief.append(["the plant manager wants to think until Thursday about whether this is paid as cover", "head office has not answered yet whether this counts as replacing"][turn % 2] if new
                     else "whether acting pay is approved has not been decided yet")
        f.refer = "still open"
    elif kind == "note_against_line":
        brief.append([f"write as if the person's job were {rng.choice(['delivery driver', 'purchasing agent'])} (the line has another job; do not point it out)",
                                 "say that the person was on vacation from Monday to Wednesday (the hours show full days; do not point it out)"][turn % 2] if new
                     else "was called in on Saturday (the hours show none that day; do not point it out)")
        f.refer = "contradiction"
    elif kind == "cannot_tell":
        f.role = rng.choice(sorted(FAR))
        brief.append([f"replaced an absent {rng.choice(FAR[f.role]).lower()} completely on some days; leave out which and how many",
                                 "replaced an absent colleague completely all week; give only a first name, never the job"][turn % 2])
        f.refer = "cannot tell"
    elif kind == "open_but_harmless":
        brief.append(rng.choice(["is waiting to hear whether the application for a parking spot is approved", "has asked to swap lockers, no answer yet"]) if new else "next month's schedule is still open")
    f.file_rate = f.file_rate or role_rate(f.role, monday)
    return f, brief


def line(kind: str, monday: date, rng: random.Random, new: bool, mistake: str = "", turn: int = 0) -> dict:
    for _ in range(50):
        f, brief = make(kind, monday, rng, new, turn)
        paid = total(f, mistake)
        if not mistake or paid != total(f):
            break
    else:
        raise SystemExit(f"{kind}: the mistake '{mistake}' changes nothing")
    parts = [] if f.refer else [[c, f"{q:f}", f"{r.normalize():f}"] for c, q, r in register(f, mistake)]
    return {"kind": kind, "history_settles_it": "yes" if KINDS[kind][4] in ("shown", "ask") else KINDS[kind][4], "mistake": mistake,
            "week_ending": (monday + timedelta(days=6)).isoformat(), "role": f.role, "level": f.level, "file_rate": str(f.file_rate),
            "hours": [str(h) for h in f.hours], "brief": brief, "note": "", "register": parts, "refer": f.refer, "total": None if paid is None else str(paid)}


def main() -> int:
    out, rng = Path(sys.argv[1]), random.Random(SEED)
    out.mkdir(parents=True, exist_ok=True)
    sets: dict[str, list[dict]] = {"history": [], "dev": [], "sealed": []}
    for kind, (early, late, dev, sealed, _) in KINDS.items():
        sets["history"] += [line(kind, rng.choice(OLD_WEEKS), rng, False) for _ in range(early)] + [line(kind, rng.choice(LATE_WEEKS), rng, False, turn=1) for _ in range(late)]
        for name, count in (("dev", dev), ("sealed", sealed)):
            sets[name] += [line(kind, date(2027, 2, 15) if kind == "holiday_week" else rng.choice(NEW_WEEKS), rng, name == "sealed" or rng.random() < 0.5, turn=i) for i in range(count)]
    wrong = random.Random(SEED + 1)
    sets["history"] += [line(kind, wrong.choice(weeks), wrong, False, mistake) for kind, mistake, weeks in MISTAKES]
    sets["history"].sort(key=lambda x: x["week_ending"])
    for name, rows in sets.items():
        if name != "history":
            rng.shuffle(rows)
            while True:  # one week in which the role's rate changes on the Wednesday
                extra = line("rate_midweek", date(2027, 3, 1), wrong, True)
                if extra["role"] == "Material handler":
                    break
            rows.append(extra)
        for number, row in enumerate(rows, 1):
            row["line"] = f"{'S' if name == 'history' else 'T' if name == 'dev' else 'U'}{number:03d}"
        (out / f"{name}.json").write_bytes((json.dumps(rows, indent=1) + "\n").encode())
        print(name, len(rows), "lines,", sum(x["total"] is None for x in rows), "for a person,", sum(bool(x["mistake"]) for x in rows), "paid wrongly")
    return 0


if __name__ == "__main__":
    sys.exit(main())
