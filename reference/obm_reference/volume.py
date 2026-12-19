"""Deterministic volume scenario: the same seed always writes the same files."""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from . import tables
from .model import round_money
from .seeding import Seeder

DEFAULT_SEED = 2027
CUTOVER = date(2026, 12, 31)
RATES = {"CAD": Decimal(1), "USD": Decimal("1.3742"), "EUR": Decimal("1.4918")}
DEPARTMENTS = ["SALES", "OPS", "SERVICE", "ADMIN", "ENG", "QA"]
CUSTOMER_CONTROL_ROWS = [("1200", ""), ("1200", "SALES"), ("1200", "OPS"), ("1210", "")]
VENDOR_CONTROL_ROWS = [("2000", ""), ("2000", "OPS"), ("2000", "ADMIN"), ("2010", "")]
BALANCING_ROW = ("3100", "")
SETTINGS = {
    "legal_entity": "NLK",
    "accounting_currency": "CAD",
    "cutover_date": CUTOVER.isoformat(),
    "clearing_account": "999000",
    "posting_profile": "GEN",
}


def generate(out: Path, seed: int = DEFAULT_SEED, trial_balance_rows: int = 200, open_items: int = 5000) -> int:
    """Write out/clean and out/defects. Returns the number of seeded defect records."""
    rng = random.Random(seed)
    clean = build_clean(rng, trial_balance_rows, open_items)
    tables.write_folder(out / "clean", clean)
    seeder = seed_defects(clean, rng)
    seeder.write(out / "defects")
    return len(seeder.records)


def _money(cents: int) -> str:
    return f"{Decimal(cents) / 100:.2f}"


# --- clean scenario -----------------------------------------------------------


def _accounts() -> list[tuple[str, str, str, str]]:
    """(legacy account, treatment, main account, natural side). Two legacy accounts share each main account."""
    accounts = [(str(1300 + 10 * i), "Ledger", str(130000 + 1000 * (i // 2)), "debit") for i in range(12)]
    accounts += [(str(2100 + 10 * i), "Ledger", str(210000 + 1000 * (i // 2)), "credit") for i in range(8)]
    accounts += [("3000", "Ledger", "300000", "credit"), ("3100", "Ledger", "310000", "credit")]
    accounts += [(str(4000 + 10 * i), "RetainedEarnings", "310000", "credit") for i in range(6)]
    accounts += [(str(5000 + 10 * i), "RetainedEarnings", "310000", "debit") for i in range(24)]
    accounts += [(a, "CustomerControl", "120000", "debit") for a in ("1200", "1210")]
    accounts += [(a, "VendorControl", "200000", "credit") for a in ("2000", "2010")]
    return accounts


def build_clean(rng: random.Random, trial_balance_rows: int, open_items: int) -> dict:
    accounts = _accounts()
    customers = _parties(rng, "customer", "C", 150)
    vendors = _parties(rng, "vendor", "V", 80)
    items = _open_items(rng, open_items, customers, vendors)
    used_accounts = sorted({a[2] for a in accounts} | {"120500", "190000", "200500", "999000"})
    return {
        tables.SETTINGS: json.dumps(SETTINGS, indent=2) + "\n",
        tables.ACCOUNT_MAP: [{"legacy_account": a, "treatment": t, "main_account": m} for a, t, m, _ in accounts],
        tables.RATES: [{"currency": c, "rate": str(r)} for c, r in RATES.items() if c != "CAD"],
        tables.TRIAL_BALANCE: _trial_balance(rng, trial_balance_rows, accounts, items),
        tables.OPEN_ITEMS: items,
        tables.MAIN_ACCOUNTS: [{"main_account": a, "name": f"Main account {a}"} for a in used_accounts],
        tables.DEPARTMENTS: [{"department": d, "name": d.title(), "active": "Yes"} for d in DEPARTMENTS]
        + [{"department": "RND", "name": "Closed", "active": "No"}],
        tables.CUSTOMERS: _without_currency(customers),
        tables.VENDORS: _without_currency(vendors),
        tables.POSTING_PROFILES: [
            {"party_type": "Customer", "posting_profile": "GEN", "control_account": "120000"},
            {"party_type": "Vendor", "posting_profile": "GEN", "control_account": "200000"},
        ],
    }


def _parties(rng: random.Random, column: str, prefix: str, count: int) -> list[dict]:
    return [
        {
            column: f"{prefix}-{10000 + n}",
            "name": f"Volume {column} {n:03d}",
            "default_department": rng.choice(DEPARTMENTS) if rng.random() < 0.2 else "",
            "currency": rng.choices(list(RATES), weights=[70, 20, 10])[0],
        }
        for n in range(1, count + 1)
    ]


def _without_currency(parties: list[dict]) -> list[dict]:
    """Currency drives the generated items; it is not a column of the master data files."""
    return [{name: value for name, value in party.items() if name != "currency"} for party in parties]


def _open_items(rng: random.Random, count: int, customers: list[dict], vendors: list[dict]) -> list[dict]:
    items = []
    for number in range(1, count + 1):
        is_customer = rng.random() < 0.62
        party = rng.choice(customers if is_customer else vendors)
        cents = rng.randrange(5_000, 6_000_000) * (-1 if rng.random() < 0.06 else 1)
        invoice_date = CUTOVER - timedelta(days=rng.randrange(0, 121))
        amount = Decimal(cents) / 100
        items.append(
            {
                "line_number": str(number),
                "party_type": "Customer" if is_customer else "Vendor",
                "party_account": party["customer" if is_customer else "vendor"],
                "invoice": f"{'INV' if is_customer else 'BILL'}-{number:06d}",
                "invoice_date": invoice_date.isoformat(),
                "due_date": (invoice_date + timedelta(days=rng.choice([0, 15, 30, 45, 60]))).isoformat(),
                "currency": party["currency"],
                "amount_currency": f"{amount:.2f}",
                "amount_accounting": f"{round_money(amount * RATES[party['currency']]):.2f}",
            }
        )
    return items


def _trial_balance(rng: random.Random, row_count: int, accounts: list[tuple], items: list[dict]) -> list[dict]:
    side = {account: natural for account, _, _, natural in accounts}
    fixed = CUSTOMER_CONTROL_ROWS + VENDOR_CONTROL_ROWS + [BALANCING_ROW]
    control = {a for a, _ in CUSTOMER_CONTROL_ROWS + VENDOR_CONTROL_ROWS}
    free = [(a, d) for a in sorted(side) if a not in control for d in [""] + DEPARTMENTS if (a, d) != BALANCING_ROW]
    if not 0 < row_count - len(fixed) <= len(free):
        raise ValueError(f"trial balance rows must be between {len(fixed) + 1} and {len(fixed) + len(free)}")

    cents: dict[tuple[str, str], int] = {}  # debit positive
    chosen = rng.sample(free, row_count - len(fixed))
    for where in chosen[1:]:
        cents[where] = rng.randrange(10_000, 25_000_000) * (1 if side[where[0]] == "debit" else -1)
    cents[chosen[0]] = 0  # one row with nothing on it
    cents.update(_split(rng, CUSTOMER_CONTROL_ROWS, _total_cents(items, "Customer")))
    cents.update(_split(rng, VENDOR_CONTROL_ROWS, -_total_cents(items, "Vendor")))
    cents[BALANCING_ROW] = -sum(cents.values())
    return [
        {
            "line_number": str(number),
            "legacy_account": account,
            "department": department,
            "debit": _money(max(cents[(account, department)], 0)),
            "credit": _money(max(-cents[(account, department)], 0)),
        }
        for number, (account, department) in enumerate(sorted(cents), start=1)
    ]


def _total_cents(items: list[dict], party_type: str) -> int:
    return sum(int(Decimal(i["amount_accounting"]) * 100) for i in items if i["party_type"] == party_type)


def _split(rng: random.Random, rows: list[tuple[str, str]], total: int) -> dict[tuple[str, str], int]:
    """Spread a control balance over several trial balance rows."""
    parts = [total * rng.randrange(10, 30) // 100 for _ in rows[1:]]
    return dict(zip(rows, [total - sum(parts)] + parts))


# --- seeded defects -----------------------------------------------------------


def seed_defects(clean: dict, rng: random.Random) -> Seeder:
    seeder = Seeder(clean)
    _seed_trial_balance(seeder, rng)
    _seed_open_items(seeder, rng)
    return seeder


def _take(pool: list[dict], condition=lambda row: True) -> dict:
    """Remove and return the first row that fits, so no row gets two unrelated defects."""
    row = next(r for r in pool if condition(r))
    pool.remove(row)
    return row


def _take_pair(pool: list[dict], same) -> tuple[dict, dict]:
    """Two rows that agree on same(row)."""
    first = next(r for r in pool if sum(1 for other in pool if same(other) == same(r)) > 1)
    pool.remove(first)
    return first, _take(pool, lambda r: same(r) == same(first))


def _seed_trial_balance(seeder: Seeder, rng: random.Random) -> None:
    tb = tables.TRIAL_BALANCE
    fixed = {a for a, _ in CUSTOMER_CONTROL_ROWS + VENDOR_CONTROL_ROWS + [BALANCING_ROW]}
    for account, code, main_account in (("1300", "T05", "139999"), ("1340", "T06", "120000"), ("2120", "T06", "999000")):
        seeder.seed_map(account, code, main_account=main_account)
        fixed.add(account)
    pool = [
        r for r in seeder.content[tb]
        if r["legacy_account"] not in fixed and (Decimal(r["debit"]) or Decimal(r["credit"]))
    ]
    rng.shuffle(pool)

    def line(row: dict) -> str:
        return row["line_number"]

    for _ in range(6):
        row = _take(pool)
        seeder.seed(tb, line(row), "T01", legacy_account=row["legacy_account"] + "-OLD")
    # Both T02 forms leave debit less credit unchanged, so they do not disturb the gates.
    for _ in range(3):
        row = _take(pool)
        seeder.seed(tb, line(row), "T02", **_on_the_other_side_as_negative(row))
    for _ in range(3):
        row = _take(pool)
        seeder.seed(tb, line(row), "T02", debit=_plus(row["debit"], "100.00"), credit=_plus(row["credit"], "100.00"))
    for _ in range(4):
        with_department = [r for r in pool if r["department"]]
        kept, changed = _take_pair(with_department, lambda r: r["legacy_account"])
        pool.remove(kept)
        pool.remove(changed)
        seeder.seed(tb, line(changed), "T03", department=kept["department"].lower())
        seeder.expect(tb, line(kept), "T03", f"unchanged; line {line(changed)} now has the same account and department")
    seen_accounts: dict[str, set[str]] = {"RND": set(), "MKTG": set()}
    for department in ["RND", "MKTG"] * 3:
        row = _take(pool, lambda r: r["legacy_account"] not in seen_accounts[department])
        seen_accounts[department].add(row["legacy_account"])
        seeder.seed(tb, line(row), "T04", department=department)
    row = _take(pool, lambda r: r["legacy_account"] not in seen_accounts["RND"])
    seeder.seed(
        tb, line(row), "T02;T04",
        department="RND", debit=_plus(row["debit"], "100.00"), credit=_plus(row["credit"], "100.00"),
    )
    row = _take(pool, lambda r: Decimal(r["debit"]) > 0)
    seeder.seed(tb, line(row), "B02", debit=_plus(row["debit"], "0.01"))


def _seed_open_items(seeder: Seeder, rng: random.Random) -> None:
    items = tables.OPEN_ITEMS
    pool = list(seeder.content[items])
    rng.shuffle(pool)

    def line(row: dict) -> str:
        return row["line_number"]

    for _ in range(10):
        row = _take(pool)
        seeder.seed(items, line(row), "I01", party_account=row["party_account"] + "-X")
    for _ in range(6):
        kept, changed = _take_pair(pool, lambda r: (r["party_type"], r["party_account"]))
        seeder.seed(items, line(changed), "I02", invoice=kept["invoice"].lower())
        seeder.expect(items, line(kept), "I02", f"unchanged; line {line(changed)} now has the same invoice")
    for _ in range(8):
        row = _take(pool)
        invoice_date = CUTOVER + timedelta(days=rng.randrange(1, 21))
        seeder.seed(
            items, line(row), "I03",
            invoice_date=invoice_date.isoformat(), due_date=(invoice_date + timedelta(days=30)).isoformat(),
        )
    for _ in range(8):
        seeder.seed(items, line(_take(pool)), "I04", currency=rng.choice(["GBP", "JPY"]))
    for _ in range(8):
        row = _take(pool)
        seeder.seed(items, line(row), "I05", amount_currency=_plus(row["amount_currency"], "1.00"))
    for _ in range(4):
        seeder.seed(items, line(_take(pool)), "I06", invoice="")
    for _ in range(4):
        # The accounting amount stays, so the row also fails the rate check.
        seeder.seed(items, line(_take(pool)), "I05;I06", amount_currency="0.00")
    for _ in range(8):
        row = _take(pool)
        due_date = date.fromisoformat(row["invoice_date"]) - timedelta(days=rng.randrange(1, 11))
        seeder.seed(items, line(row), "I07", due_date=due_date.isoformat())
    for party_type, gate in (("Customer", "B03"), ("Vendor", "B04")):
        row = _take(pool, lambda r: r["party_type"] == party_type and r["currency"] == "CAD")
        seeder.seed(
            items, line(row), gate,
            amount_currency=_plus(row["amount_currency"], "10.00"),
            amount_accounting=_plus(row["amount_accounting"], "10.00"),
        )


def _plus(amount: str, delta: str) -> str:
    return f"{Decimal(amount) + Decimal(delta):.2f}"


def _on_the_other_side_as_negative(row: dict) -> dict[str, str]:
    """A debit of 100 becomes a credit of -100, and the reverse."""
    if Decimal(row["debit"]) > 0:
        return {"debit": "0.00", "credit": f"{-Decimal(row['debit']):.2f}"}
    return {"debit": f"{-Decimal(row['credit']):.2f}", "credit": "0.00"}
