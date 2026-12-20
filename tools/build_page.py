"""Write docs/index.html, the results page, from measured results only.

    uv run python tools/build_page.py            write the page
    uv run python tools/build_page.py --check    fail if the page is out of date
"""

from __future__ import annotations

import csv
import json
import sys
import tempfile
from pathlib import Path

from obm_reference.batch import run
from obm_reference.faults import FAULTS, run_with_fault
from obm_reference.loader import load_dataset
from pay_reference.cli import main as pay_cli

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE, PAGE = ROOT / "tools" / "page_template.html", ROOT / "docs" / "index.html"
CHECKS = {"MainAccount": "Ledger accounts", "Control": "Customer and vendor totals", "Clearing": "Clearing account",
          "Customer": "Each customer", "Vendor": "Each vendor"}
MISTAKES = {"wrong_customer": "Invoice on the wrong customer", "amount_edited": "Amount changed by 100.00",
            "journal_not_posted": "Vendor journal never posted"}


def read_json(path: str) -> dict:
    return json.loads((ROOT / path).read_text("utf-8"))


def reconciliation(data, lines) -> dict:
    names = {p.account: p.name for p in [*data.target.customers.values(), *data.target.vendors.values()]}
    return {CHECKS[check]: {
        "lines": sum(line.check == check for line in lines),
        "differences": [{"name": names.get(line.party) or line.main_account, "expected": str(line.expected),
                         "posted": str(line.posted), "difference": str(line.difference)}
                        for line in lines if line.check == check and line.difference],
    } for check in CHECKS}


def migration() -> list[dict]:
    data = load_dataset(ROOT / "data" / "clean")
    faults = {f.name: f for f in FAULTS}
    stories = [{"name": label, "checks": reconciliation(data, run_with_fault(data, faults[name]).lines)}
               for name, label in MISTAKES.items()]
    return [*stories, {"name": "No mistake", "checks": reconciliation(data, run(data).reconciliation.lines)}]


def pay_lines() -> list[dict]:
    with tempfile.TemporaryDirectory() as folder:
        original, sys.stdout = sys.stdout, open(Path(folder) / "console.txt", "w", encoding="utf-8")
        try:
            pay_cli(["run", "--data", str(ROOT / "data/pay/exceptions"), "--out", folder])
        finally:
            sys.stdout.close()
            sys.stdout = original
        return json.loads((Path(folder) / "lines.json").read_text("utf-8"))


def suggestions() -> list[dict]:
    with open(ROOT / "data/titles/test.csv", encoding="utf-8", newline="") as file:
        cases = list(csv.DictReader(file))
    names = {row["role"]: row["name"] for row in csv.DictReader(
        open(ROOT / "data/titles/roles.csv", encoding="utf-8", newline=""))}
    answers = read_json("data/titles/runs/test-1.json")["suggestions"]
    return [{"title": c["raw_title"], "suggested": names.get(answers[c["case"]]["role"], ""),
             "right": names.get(c["right_role"], ""), "reason": answers[c["case"]]["reason"]} for c in cases]


def numbers() -> dict:
    impact = read_json("docs/impact.json")
    pay = impact["pay_rules"]
    migration_run, pay_run = impact["volume_defects"], pay["volume_exceptions"]
    faults = [impact["fault_injection_clean_sample"], pay["fault_injection_clean_sample"]]
    return {
        "rows": migration_run["trial_balance_rows"] + migration_run["open_item_rows"],
        "people": pay_run["people_processed"],
        "seeded": migration_run["defects_seeded"] + pay_run["codes_seeded"],
        "caught": migration_run["defects_caught"] + pay_run["codes_caught"],
        "false_alarms": migration_run["false_positives"] + pay_run["false_alarms"],
        "faults": sum(f["faults_injected"] for f in faults), "faults_found": sum(f["faults_detected"] for f in faults),
        "mutations": impact["mutation_check"]["mutations"], "killed": impact["mutation_check"]["killed"],
        "tests": impact["tests"]["passed"],
    }


def build() -> bytes:
    data = {"migration": migration(), "pay": pay_lines(), "ai": read_json("docs/ai_results.json"),
            "suggestions": suggestions(), "policy": read_json("docs/policy_results.json"), "numbers": numbers()}
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return TEMPLATE.read_text("utf-8").replace("/*DATA*/null", text).encode("utf-8")


def main() -> int:
    page = build()
    if "--check" in sys.argv:
        current = PAGE.exists() and PAGE.read_bytes() == page
        print("docs/index.html is up to date" if current else "docs/index.html is out of date: run tools/build_page.py")
        return 0 if current else 1
    PAGE.write_bytes(page)
    print(f"wrote docs/index.html ({len(page) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
