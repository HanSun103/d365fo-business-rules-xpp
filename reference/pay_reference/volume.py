"""Deterministic volume scenario: the same seed always writes the same files.

Amounts in the approved file come from the rate each rule was generated with, not from the
rule search, so a wrong search shows up as a difference.
"""

from __future__ import annotations

import json
import random
from decimal import Decimal
from pathlib import Path

from obm_reference.model import round_money

from . import files
from .seeding import Seeder

DEFAULT_SEED = 2027
DEPARTMENTS = ["SALES", "OPS", "SERVICE", "ADMIN", "ENG", "QA"]
LEVELS = {"": 60, "JR": 14, "SR": 18, "LEAD": 8}  # level and share
SETTINGS = {
    "run": "PAY-2027-01A-VOL",
    "period_start": "2027-01-01",
    "period_end": "2027-01-15",
    "journal_name": "PAY",
    "expense_account": "610000",
    "accrual_account": "215000",
    "created_by": "payroll.admin",
}

# Which exceptions to the general rate a role has: (level, department) -> added to the rate.
EXCEPTIONS = {
    "general": {},
    "level": {("SR", ""): "3.40", ("LEAD", ""): "5.15"},
    "department": {("", "OPS"): "0.85", ("", "SERVICE"): "1.10"},
    "both": {("SR", ""): "3.40", ("", "OPS"): "0.85", ("SR", "OPS"): "4.60"},
}
# role: (general rate, kind of exceptions, raw titles)
ROLES = {
    "ACCT-CLERK": ("27.50", "level", ["Acctg Clk", "A/P Clerk", "Acct Clerk II"]),
    "ACCOUNTANT": ("42.10", "level", ["Staff Acct", "Accountant", "Internal Auditor"]),
    "BOOKKEEPER": ("30.25", "level", ["Bkkpr", "Acctg Tech", "Full Cycle Bookkeeper"]),
    "FIN-MGR": ("61.50", "general", ["Finance Mgr", "Controller"]),
    "HR-OFFICER": ("36.75", "general", ["HR Officer", "Recruiter", "Staffing Off."]),
    "BUYER": ("37.40", "general", ["Buyer", "Purch Agent", "Procurement Off."]),
    "ADMIN-ASST": ("26.80", "both", ["Admin Asst", "Adm. Assistant", "Exec Asst"]),
    "OFFICE-CLERK": ("23.60", "level", ["Office Clk", "Gen Office Clerk", "Filing Clerk"]),
    "LOGISTICS": ("31.20", "general", ["Logistics Coord", "Transp Coord", "Dispatch Coord"]),
    "SC-SUPV": ("35.55", "both", ["Whse Supv", "Shipping Supv", "Sched Supervisor"]),
    "SHIPPER": ("22.45", "department", ["Shpr/Rcvr", "Receiver", "Shipping Clk"]),
    "STOREKEEPER": ("24.35", "department", ["Storekeeper", "Parts Clk", "Tool Crib Att."]),
    "INVENTORY": ("25.15", "general", ["Inv Control Clk", "Inventory Analyst", "Cycle Counter"]),
    "HANDLER": ("21.90", "department", ["Mat Hndlr", "Whse Worker", "Order Picker"]),
    "DRIVER": ("28.85", "department", ["Truck Drvr AZ", "Driver - Class 1", "Tractor Trailer Drvr"]),
    "SALES-REP": ("33.10", "level", ["Sales Rep", "Acct Exec", "Inside Sales"]),
    "SALES-MGR": ("58.25", "general", ["Corp Sales Mgr", "Regional Sales Mgr"]),
    "IT-SUPPORT": ("32.65", "level", ["Help Desk Tech", "User Support", "IT Support"]),
}
RARE = {"FIN-MGR", "SALES-MGR"}  # few people, so an edited rule does not swamp the other exceptions
UNKNOWN_TITLES = ["Coord - Special Proj", "Temp (agency)", "Spvsr", "Assoc II", "Team Member", ""]


def generate(out: Path, seed: int = DEFAULT_SEED, employees: int = 2000) -> int:
    """Write out/clean and out/exceptions. Returns the number of seeded codes."""
    rng = random.Random(seed)
    clean = build_clean(rng, employees)
    files.write_folder(out / "clean", clean)
    seeder = seed_exceptions(clean, rng)
    seeder.write(out / "exceptions")
    return len(seeder.records)


# --- clean scenario -----------------------------------------------------------


def build_clean(rng: random.Random, count: int) -> dict:
    people, approved = [], []
    weights = [0.7 if role in RARE else 10 for role in ROLES]
    for number in range(1, count + 1):
        role = rng.choices(list(ROLES), weights)[0]
        level = rng.choices(list(LEVELS), LEVELS.values())[0]
        department = rng.choice(DEPARTMENTS)
        hours = Decimal(rng.choice(["82.50", "88.00", "75.00", "37.50"])) + rng.choice([0, 0, 0, Decimal("2.25"), Decimal("4.75")])
        people.append(
            {
                "line_number": str(number),
                "employee": f"E-{10000 + number}",
                "raw_title": _typed(rng, rng.choice(ROLES[role][2])),
                "level": level,
                "department": department,
                "hours": f"{hours:.2f}",
            }
        )
        approved.append({"employee": f"E-{10000 + number}", "amount": f"{round_money(hours * _rate(role, level, department)):.2f}"})
    return {
        files.SETTINGS: json.dumps(SETTINGS, indent=2) + "\n",
        files.TITLE_MAP: [
            {"raw_title": title, "role": role, "approved_by": "hr.reviewer", "approved_at": "2026-12-10T10:00"}
            for role, (_, _, titles) in ROLES.items()
            for title in titles
        ],
        files.RULES: _rules(rng),
        files.EMPLOYEES: people,
        files.APPROVED_PAY: approved,
    }


def _rate(role: str, level: str, department: str) -> Decimal:
    general, kind, _ = ROLES[role]
    added = EXCEPTIONS[kind]
    scope = next((s for s in ((level, department), (level, ""), ("", department)) if s in added), None)
    return Decimal(general) + Decimal(added[scope] if scope else 0)


def _typed(rng: random.Random, title: str) -> str:
    """The same title as different people typed it."""
    return rng.choice([title, title, title.upper(), title.lower(), title.replace(" ", "  ")])


def _rules(rng: random.Random) -> list[dict]:
    rows = []
    for role, (general, kind, _) in ROLES.items():
        for (level, department), added in {("", ""): "0", **EXCEPTIONS[kind]}.items():
            rate = Decimal(general) + Decimal(added)
            changed = role not in RARE and rng.random() < 0.5
            if changed:
                rows.append(_rule(len(rows) + 1, role, level, department, rate - Decimal("0.75"), valid_to="2026-12-31"))
            rows.append(_rule(len(rows) + 1, role, level, department, rate, valid_from="2027-01-01" if changed else "2026-01-01"))
    return rows


def _rule(number: int, role: str, level: str, department: str, rate: Decimal, valid_from: str = "2026-01-01", valid_to: str = "") -> dict:
    return {
        "rule": f"V{number:03d}", "role": role, "level": level, "department": department,
        "hourly_rate": f"{rate:.2f}", "valid_from": valid_from, "valid_to": valid_to,
    }


# --- seeded exceptions --------------------------------------------------------


def seed_exceptions(clean: dict, rng: random.Random) -> Seeder:
    seeder = Seeder(clean)
    role_of = {title.casefold(): role for role, (_, _, titles) in ROLES.items() for title in titles}
    pool = list(seeder.content[files.EMPLOYEES])
    rng.shuffle(pool)

    def take_all(roles: set[str], levels=tuple(LEVELS), departments=tuple(DEPARTMENTS)) -> list[dict]:
        """Every row a changed rule touches, removed from the pool so no row gets two unrelated cases."""
        rows = [
            r for r in pool
            if role_of[" ".join(r["raw_title"].split()).casefold()] in roles and r["level"] in levels and r["department"] in departments
        ]
        for row in rows:
            pool.remove(row)
        return rows

    _seed_rules(seeder, take_all)

    def take(count: int) -> list[str]:
        return [pool.pop()["line_number"] for _ in range(count)]

    for line in take(14):
        seeder.edit_line(line, "P01", raw_title=rng.choice(UNKNOWN_TITLES))
    for line in take(6):
        seeder.copy_line(line, employee=seeder.line(line)["employee"].lower())
    for line in take(8):
        seeder.edit_line(line, "P06", hours=rng.choice(["0.00", "-7.50"]))
    for line in take(10):
        seeder.remove_approved(line)
    for line in take(8):
        amount = Decimal(seeder.approved_amount(line)) + rng.choice([Decimal("0.01"), Decimal("-0.01"), Decimal("90.00")])
        seeder.edit_approved(line, "P08", f"{amount:.2f}")
    for line in take(6):
        seeder.edit_line(line, "P08", hours=f"{Decimal(seeder.line(line)['hours']) + 1:.2f}")
    for code, change in (("P01", {"raw_title": "New Hire"}), ("P06", {"hours": "0.00"})):
        for line in take(3):
            seeder.edit_line(line, code, **change)
            seeder.remove_approved(line)
    for number in range(1, 9):
        seeder.add_approved(f"E-{90000 + number}", f"{rng.randrange(100_000, 350_000) / 100:.2f}")
    return seeder


def _seed_rules(seeder: Seeder, take_all) -> None:
    """Rule edits. Each one is recorded on every line it touches."""
    general = {r["role"]: r for r in seeder.content[files.RULES] if not (r["level"] or r["department"] or r["valid_to"])}
    change = seeder.end_rule(general["FIN-MGR"]["rule"], "2026-12-31")
    for row in take_all({"FIN-MGR"}):
        seeder.expect(row["line_number"], row["employee"], "P03", change)
    change = seeder.end_rule(general["SALES-MGR"]["rule"], "2027-01-10", new_rate="59.40")
    for row in take_all({"SALES-MGR"}):
        seeder.expect(row["line_number"], row["employee"], "P05;P08", change)
    # A new rule at the general rate changes no amount. Where the role also has a rule for the
    # other field, the two tie.
    for role, scope, tied in (
        ("SALES-REP", {"department": "SALES"}, {"levels": ("SR", "LEAD"), "departments": ("SALES",)}),
        ("HANDLER", {"level": "LEAD"}, {"levels": ("LEAD",), "departments": ("OPS", "SERVICE")}),
    ):
        rule = {"rule": f"TIE-{role}", "valid_from": "2026-01-01", **scope}
        change = seeder.add_rule({**general[role], **rule})
        for row in take_all({role}, **tied):
            seeder.expect(row["line_number"], row["employee"], "P04", change)
