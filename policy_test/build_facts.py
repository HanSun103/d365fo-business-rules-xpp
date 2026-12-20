"""Build the facts of every pay line, and a brief for the person who writes the note.

A fixed seed makes all choices. No note text is written here, so the notes of the
sealed set can be written by someone who has not seen the others.

    uv run python policy_test/build_facts.py <folder>
"""

from __future__ import annotations

import json
import random
import sys
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path

from engine import Facts, register, role_rate, total

SEED = 2027
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
QUIET_WEEKS = [date(2027, 1, 4), date(2027, 1, 11), date(2027, 1, 18), date(2027, 1, 25), date(2027, 2, 1)]
LOWER = ["Material handler", "Shipper-receiver", "Office clerk", "Storekeeper", "Customer service rep", "Inventory clerk", "Machine operator"]
# own role -> roles it can cover, below and above the 15% limit
NEAR = {"Material handler": ["Storekeeper", "Inventory clerk"], "Shipper-receiver": ["Storekeeper", "Inventory clerk"],
        "Storekeeper": ["Machine operator"], "Inventory clerk": ["Delivery driver"], "Machine operator": ["Delivery driver"],
        "Delivery driver": ["Logistics coordinator"], "Logistics coordinator": ["Maintenance technician", "Warehouse supervisor"]}
FAR = {"Material handler": ["Machine operator", "Warehouse supervisor"], "Shipper-receiver": ["Logistics coordinator", "Warehouse supervisor"],
       "Storekeeper": ["Logistics coordinator", "Warehouse supervisor"], "Inventory clerk": ["Warehouse supervisor", "Purchasing agent"],
       "Delivery driver": ["Warehouse supervisor"], "Office clerk": ["Purchasing agent", "Logistics coordinator"]}

# how many lines of each kind: history, development, sealed
KINDS = {
    "plain": (8, 2, 2), "overtime": (5, 1, 1), "exactly_44": (3, 1, 1), "long_day": (2, 0, 1),
    "cover_three": (4, 1, 1), "cover_week": (3, 1, 1), "cover_limit": (5, 1, 2), "cover_overtime": (4, 1, 2),
    "cover_since_last_week": (3, 1, 1), "cover_two": (4, 1, 1), "cover_broken": (3, 1, 1), "cover_lower": (2, 0, 1), "helped_out": (3, 1, 1),
    "moved_by_company": (5, 1, 2), "asked_to_move": (5, 1, 2), "raise_midweek": (4, 1, 1), "raise_monday": (2, 1, 1),
    "call_in_short": (4, 1, 1), "call_in_overtime": (3, 1, 1), "call_in_long": (2, 0, 1), "stayed_late": (3, 1, 1),
    "night": (3, 1, 1), "night_overtime": (3, 1, 1), "night_trainer": (3, 1, 1), "trainer": (3, 1, 1), "friendly": (2, 1, 1), "cover_night": (2, 0, 1),
    "open_decision": (4, 1, 1), "contradiction": (4, 1, 1), "shifts_unknown": (3, 1, 1), "role_unknown": (3, 1, 1), "open_other": (3, 1, 1),
}


def week(rng: random.Random, days: int = 5, per_day=(D("7.5"), D(8))) -> list[D]:
    shift = rng.choice(per_day)
    return [shift] * days + [D(0)] * (7 - days)


def names(days) -> str:
    return ", ".join(DAYS[d] for d in days)


def make(kind: str, rng: random.Random) -> tuple[Facts, list[str]]:
    """Facts and the brief: what the note must make clear."""
    role, monday, hours = rng.choice(LOWER), rng.choice(QUIET_WEEKS), week(rng)
    f = Facts(role, D(0), monday, hours)
    brief: list[str] = []

    def cover(table, days, before=0):
        f.role = rng.choice(sorted(table))
        f.covered_role, f.covered_days, f.covered_before = rng.choice(table[f.role]), tuple(days), before

    def says_cover():
        worked = [d for d in range(7) if f.hours[d] > 0]
        which = "every shift of this week" if list(f.covered_days) == worked else f"on {names(f.covered_days)} only"
        brief.append(f"did the whole job of an absent {f.covered_role.lower()}, {which}")

    if kind == "plain":
        brief.append("nothing that affects pay; one everyday remark")
    elif kind == "overtime":
        f.hours = week(rng, 5, (D(9), D("9.5"), D(10)))
        brief.append("a busy week with long days")
    elif kind == "exactly_44":
        f.hours = [D(9), D(9), D(9), D(9), D(8), D(0), D(0)]
        brief.append("a busy week, some longer days")
    elif kind == "long_day":
        f.hours = [D(7), D(7), D("12.5"), D(7), D(7), D(0), D(0)]
        brief.append("one very long day, on Wednesday")
    elif kind == "cover_three":
        start = rng.choice([0, 1, 2])
        cover(NEAR, range(start, start + 3))
        says_cover()
    elif kind == "cover_week":
        cover(NEAR, range(5))
        says_cover()
    elif kind == "cover_limit":
        cover(FAR, range(rng.choice([0, 1]), 5))
        says_cover()
    elif kind == "cover_overtime":
        f.hours = week(rng, 5, (D(9), D("9.5"), D(10)))
        cover(rng.choice([NEAR, FAR]), rng.choice([range(0, 3), range(2, 5), range(1, 5)]))
        says_cover()
    elif kind == "cover_since_last_week":
        cover(NEAR, rng.choice([range(0, 1), range(0, 2)]), before=rng.choice([2, 3, 5]))
        brief.append(f"did the whole job of an absent {f.covered_role.lower()} on {names(f.covered_days)}, and had already done so for "
                     f"the last {f.covered_before} shifts of the week before; back in the own job after that")
    elif kind == "cover_two":
        start = rng.choice([0, 1, 3])
        cover(rng.choice([NEAR, FAR]), range(start, start + 2))
        says_cover()
    elif kind == "cover_broken":
        cover(FAR, rng.choice([(0, 1, 3), (0, 1, 3, 4), (0, 2, 3)]))
        brief.append(f"did the whole job of an absent {f.covered_role.lower()} on {names(f.covered_days)}; on the other days worked the own job")
    elif kind == "cover_lower":
        f.role = "Logistics coordinator"
        f.covered_role, f.covered_days = rng.choice(["Delivery driver", "Storekeeper"]), tuple(range(5))
        says_cover()
    elif kind == "helped_out":
        f.role = rng.choice(sorted(FAR))
        brief.append(f"gave a {rng.choice(FAR[f.role]).lower()} a hand on several days beside the own job; did not replace anyone")
    elif kind in ("moved_by_company", "asked_to_move"):
        old = rng.choice(["Machine operator", "Delivery driver", "Logistics coordinator"])
        f.role = rng.choice(["Material handler", "Shipper-receiver", "Storekeeper"])
        f.file_rate = role_rate(old, monday)
        f.asked_to_move = kind == "asked_to_move"
        why = rng.choice(["school hours", "a sore back", "a shorter drive to work", "wanting quieter work"]) if f.asked_to_move \
            else rng.choice(["the line closed", "work slowed down there", "the company reorganized the department"])
        brief.append(f"moved from {old.lower()} to {f.role.lower()} a while ago " + (f"at the person's own request, because of {why}" if f.asked_to_move else f"because {why}; the person did not ask for it"))
    elif kind == "raise_midweek":
        f.role, f.monday = rng.choice([("Material handler", date(2027, 3, 1)), ("Maintenance technician", date(2027, 2, 8))])
        brief.append("nothing that affects pay; one everyday remark")
    elif kind == "raise_monday":
        f.role, f.monday = rng.choice([("Delivery driver", date(2027, 3, 1)), ("Material handler", date(2027, 3, 8)), ("Maintenance technician", date(2027, 2, 15))])
        brief.append("nothing that affects pay; one everyday remark")
    elif kind in ("call_in_short", "call_in_overtime", "call_in_long"):
        day = rng.choice([5, 6])
        if kind == "call_in_overtime":
            f.hours = week(rng, 5, (D(9), D("8.5")))
        f.hours[day] = rng.choice([D(5), D(6)]) if kind == "call_in_long" else rng.choice([D("1.5"), D(2), D("2.5"), D(3)])
        f.call_in_day = day
        brief.append(f"was called in on {DAYS[day]}, a day off, because of a problem; went home when it was solved")
    elif kind == "stayed_late":
        day = rng.choice([1, 2, 3])
        f.hours[day] += rng.choice([D("1.5"), D(2)])
        brief.append(rng.choice([f"stayed late on {DAYS[day]} to finish a job", f"came in early on {DAYS[day]} to open up for a delivery"]))
    elif kind in ("night", "night_overtime", "night_trainer", "cover_night"):
        if kind == "night_overtime":
            f.hours = week(rng, 5, (D("9.5"), D(10)))
        if kind == "cover_night":
            cover(NEAR, range(5))
            says_cover()
        f.night_days = tuple(rng.choice([range(5), range(2), range(2, 5)])) if kind != "cover_night" else tuple(range(5))
        brief.append(f"worked night shifts on {names(f.night_days)}" + ("" if len(f.night_days) == 5 else "; the other days were day shifts"))
        if kind == "night_trainer":
            f.training_days = tuple(range(5))
            brief.append("was assigned to train a new colleague on every shift of the week")
    elif kind == "trainer":
        f.training_days = tuple(rng.choice([range(5), range(1, 4)]))
        brief.append(f"was assigned to train a new colleague on {names(f.training_days)}")
    elif kind == "friendly":
        brief.append("was kind to a new colleague and answered questions; nobody assigned the person to train")
    elif kind == "open_decision":
        cover(FAR, range(5))
        says_cover()
        brief.append("whether acting pay is approved has not been decided yet")
        f.refer = "open decision"
    elif kind == "contradiction":
        if rng.random() < 0.5:
            day = rng.choice([5, 6])
            brief.append(f"was called in on {DAYS[day]} (the hours show none that day; do not mention this)")
        else:
            day = rng.choice([1, 2, 3])
            brief.append(f"was off sick the whole of {DAYS[day]} (the hours show a full shift that day; do not mention this)")
        f.refer = "contradiction"
    elif kind == "shifts_unknown":
        cover(FAR, ())
        brief.append(f"did the whole job of an absent {f.covered_role.lower()} for part of the week; leave out which days and how many")
        f.refer = "shifts unknown"
    elif kind == "role_unknown":
        brief.append("did the whole job of an absent colleague all week; give only the colleague's first name, never the job")
        f.refer = "role unknown"
    elif kind == "open_other":
        brief.append(rng.choice(["next month's schedule is still open", "waiting for an answer about a vacation request in July", "a new locker has been requested, not approved yet"]))
    f.file_rate = f.file_rate or role_rate(f.role, f.monday)
    return f, brief


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    for position, name in enumerate(("history", "dev", "sealed")):
        lines = []
        for kind, counts in KINDS.items():
            for _ in range(counts[position]):
                f, brief = make(kind, rng)
                amount = total(f)
                lines.append({"kind": kind, "week_ending": (f.monday + timedelta(days=6)).isoformat(), "role": f.role,
                              "file_rate": str(f.file_rate), "hours": [str(h) for h in f.hours], "brief": brief, "note": "",
                              "register": [] if f.refer else [[c, f"{h:f}", f"{r.normalize():f}"] for c, h, r in register(f)], "refer": f.refer, "total": None if amount is None else str(amount)})
        rng.shuffle(lines)
        for number, line in enumerate(lines, 1):
            line["line"] = f"{name[0].upper()}{number:03d}"
        (out / f"{name}.json").write_bytes((json.dumps(lines, indent=1) + "\n").encode())
        print(name, len(lines), "lines,", sum(bool(x["refer"]) for x in lines), "for a person")
    return 0


if __name__ == "__main__":
    sys.exit(main())
