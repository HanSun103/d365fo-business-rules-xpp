"""Rebuild data/pay/exceptions from data/pay/clean.

Each statement below is one seeded case: the edit, and the codes it must cause.
Run: uv run python tools/build_pay_exceptions.py
"""

from pathlib import Path

from pay_reference import files
from pay_reference.seeding import Seeder

PAY = Path(__file__).resolve().parents[1] / "data" / "pay"


def build(clean: Path = PAY / "clean", exceptions: Path = PAY / "exceptions") -> Seeder:
    s = Seeder(files.read_folder(clean))

    # P01: titles nobody has mapped, one of them blank
    s.edit_line(6, "P01", raw_title="Sls Support - Temp")
    s.edit_line(24, "P01", raw_title="")
    s.edit_line(33, "P01", raw_title="Lead Hand - Parts")
    # P01 and P07: a title nobody has mapped, and no approved amount
    s.edit_line(31, "P01", raw_title="Svc Coord")
    s.remove_approved(31)

    # P02: one employee twice
    s.copy_line(18)

    # P03: the IT-SUPPORT rule ended and nobody renewed it
    s.expect(40, "E-1040", "P03", s.end_rule("R18", "2026-12-31"))

    # P04: a new level rule meets the department rule
    lead_rule = {
        "rule": "R26", "role": "HANDLER", "level": "LEAD", "department": "",
        "hourly_rate": "23.50", "valid_from": "2027-01-01", "valid_to": "",
    }
    s.edit_line(28, "P04", level="LEAD", because=s.add_rule(lead_rule))

    # P05: the rate changed inside the period. The approved file has the new rate for the buyer ...
    s.edit_approved(39, "P05", "3176.25", because=s.end_rule("R06", "2027-01-10", new_rate="38.50"))
    # ... but still the old one for the accountant
    s.expect(37, "E-1037", "P05;P08", s.end_rule("R02", "2027-01-08", new_rate="43.25"))

    # P06: no hours, and negative hours for someone without an approved amount
    s.edit_line(12, "P06", hours="0.00")
    s.edit_line(22, "P06", hours="-8.00")
    s.remove_approved(22)

    # P07: missing from the approved file
    s.remove_approved(38)

    # P08: digits swapped in the approved file, and hours that changed after approval
    s.edit_approved(3, "P08", "3120.00")
    s.edit_approved(20, "P08", "2583.80")
    s.edit_approved(35, "P08", "2563.88")
    s.edit_line(16, "P08", hours="80.00")

    # P09: approved pay for someone who has left
    s.add_approved("E-0987", "1942.50")

    s.write(exceptions)
    return s


if __name__ == "__main__":
    seeder = build()
    print(f"Wrote data/pay/exceptions with {len(seeder.records)} seeded codes")
