"""Rebuild data/defects from data/clean.

Each statement below is one seeded defect: the edit, and the code it must cause.
Run: uv run python tools/build_defects.py
"""

from pathlib import Path

from obm_reference import tables
from obm_reference.seeding import Seeder

ROOT = Path(__file__).resolve().parents[1]
TB, ITEMS = tables.TRIAL_BALANCE, tables.OPEN_ITEMS


def build(clean: Path = ROOT / "data" / "clean", defects: Path = ROOT / "data" / "defects") -> Seeder:
    s = Seeder(tables.read_folder(clean))

    # Trial balance rows
    s.seed(TB, 39, "T01", legacy_account="6550")
    s.seed(TB, 18, "T02", debit="-18740.25", credit="0.00")
    s.seed(TB, 35, "T02", debit="47912.45", credit="100.00")
    s.seed(TB, 31, "T03", department="sales")
    s.expect(TB, 29, "T03", "unchanged; line 31 now has the same account and department in another case")
    s.seed(TB, 12, "T04", department="RND")
    s.seed(TB, 34, "T04", department="MKTG")
    s.seed(TB, 37, "T02;T04", department="MKTG", debit="6910.20", credit="500.00")
    s.seed_map("1400", "T05", main_account="140099")
    s.seed_map("1250", "T06", main_account="120000")
    s.seed_map("1900", "T06", main_account="999000")

    # Open item rows
    s.seed(ITEMS, 6, "I01", party_account="C-1030")
    s.seed(ITEMS, 28, "I01", party_account="C-1002")
    s.seed(ITEMS, 5, "I02", invoice="inv-26-4467")
    s.expect(ITEMS, 4, "I02", "unchanged; line 5 now has the same invoice in another case")
    s.seed(ITEMS, 14, "I03", invoice_date="2027-01-04")
    s.seed(ITEMS, 26, "I04", currency="GBP")
    s.seed(ITEMS, 9, "I05", amount_currency="8254.65")
    s.seed(ITEMS, 21, "I06", invoice="")
    s.seed(ITEMS, 22, "I06", invoice="")
    s.seed(ITEMS, 17, "I05;I06", amount_currency="0.00")
    s.seed(ITEMS, 29, "I07", due_date="2026-12-01")

    # Gates: edits that leave every row valid on its own
    s.seed(TB, 2, "B02", debit="12500.10")
    s.seed(ITEMS, 15, "B03", amount_currency="31020.00", amount_accounting="31020.00")
    s.seed(ITEMS, 18, "B04", amount_currency="22570.00", amount_accounting="22570.00")

    s.write(defects)
    return s


if __name__ == "__main__":
    seeder = build()
    print(f"Wrote data/defects with {len(seeder.records)} seeded defect records")
