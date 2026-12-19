"""Write the CSV files for the Power BI report in powerbi/.

    uv run python tools/export_powerbi.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from build_page import CHECKS, MISTAKES, pay_lines, read_json, suggestions
from obm_reference.batch import run
from obm_reference.faults import FAULTS, run_with_fault
from obm_reference.loader import load_dataset
from obm_reference.tables import write_table

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "powerbi"
REASONS = {"P01": "Unknown job title", "P02": "Person listed twice", "P03": "No rule fits", "P04": "Two rules tie",
           "P05": "Rate changed mid-period", "P06": "Hours missing or negative", "P07": "No approved amount",
           "P08": "Differs from approved file", "P09": "Approved but not in run"}


def reconciliation_rows() -> list[dict]:
    data = load_dataset(ROOT / "data" / "clean")
    names = {p.account: p.name for p in [*data.target.customers.values(), *data.target.vendors.values()]}
    results = {"No mistake": run(data).reconciliation}
    results |= {MISTAKES[f.name]: run_with_fault(data, f) for f in FAULTS if f.name in MISTAKES}
    return [{"scenario": scenario, "check": CHECKS[line.check], "account_or_party": line.party or line.main_account,
             "name": names.get(line.party, ""), "department": line.department, "expected": line.expected,
             "posted": line.posted, "difference": line.difference}
            for scenario, result in results.items() for line in result.lines]


def main() -> int:
    lines = pay_lines()
    write_table(OUT / "reconciliation.csv", reconciliation_rows())
    write_table(OUT / "pay_lines.csv", [
        {"line_key": i, **{k: line[k] for k in ("employee", "raw_title", "role", "level", "department", "hours", "rule",
                                                "hourly_rate", "calculated", "approved", "status")},
         "how_it_was_reached": " ".join(step["text"] for step in line["trace"])}
        for i, line in enumerate(lines, 1)])
    write_table(OUT / "pay_reasons.csv", [
        {"line_key": i, "code": code, "reason": REASONS[code]}
        for i, line in enumerate(lines, 1) for code in line["codes"].split(";") if code])
    results = read_json("docs/ai_results.json")["results"]
    write_table(OUT / "ai_methods.csv", [
        {"method": method, "result": label, "titles": r[key]}
        for method, r in results.items()
        for key, label in (("right_role", "Right role"), ("rightly_silent", "Rightly no suggestion"),
                           ("silent_but_role_exists", "Missed"), ("wrong_role", "Wrong role"))])
    write_table(OUT / "ai_suggestions.csv", suggestions())
    print("wrote", *sorted(p.name for p in OUT.glob("*.csv")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
