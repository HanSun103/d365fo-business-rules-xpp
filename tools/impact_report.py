"""Measure everything and write docs/impact.json.

Nothing in the file is typed in: every figure comes from a run made here, and
each section names the single command that reproduces it. Run times depend on
the machine; every other figure is fixed by the data and the seed.

Run: uv run python tools/impact_report.py
"""

from __future__ import annotations

import json
import platform
import subprocess
import sys
import time
import xml.etree.ElementTree as ElementTree
from collections import Counter
from decimal import Decimal
from pathlib import Path

from obm_reference import tables, volume
from obm_reference.batch import run
from obm_reference.cli import fault_results
from obm_reference.loader import load_dataset
from obm_reference.seeding import score
from obm_reference.validation import validate
from pay_reference import files as pay_files, volume as pay_volume
from pay_reference.cli import fault_results as pay_fault_results
from pay_reference.loader import load_run
from pay_reference.report import matching_approved
from pay_reference.review import apply_review
from pay_reference.run import PayRun, finish
from pay_reference.seeding import score as pay_score

import mutation_check

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"


def timed(action):
    start = time.perf_counter()
    result = action()
    return result, round(time.perf_counter() - start, 3)


def clean_run(folder: Path) -> dict:
    data = load_dataset(folder)
    result, seconds = timed(lambda: run(data))
    recon = result.reconciliation
    return {
        "trial_balance_rows": len(data.trial_balance),
        "open_item_rows": len(data.open_items),
        "rows_rejected": sum(bool(r.codes) for r in result.batch.validation.trial_balance + result.batch.validation.open_items),
        "gates_fired": list(result.batch.validation.gates),
        "journal_lines": sum(len(j.lines) for j in result.batch.journals.values()),
        "ledger_entries": len(result.books.ledger),
        "party_transactions": len(result.books.parties),
        "reconciliation_lines": len(recon.lines),
        "reconciliation_status": recon.status,
        "residual_difference": str(sum((abs(line.difference) for line in recon.lines), Decimal("0.00"))),
        "seconds_validate_to_reconcile": seconds,
    }


def defect_run(folder: Path) -> dict:
    data = load_dataset(folder)
    validation, seconds = timed(lambda: validate(data))
    found = score(validation, tables.read_table(folder / tables.SEEDED_DEFECTS))
    return {
        "trial_balance_rows": len(data.trial_balance),
        "open_item_rows": len(data.open_items),
        "defects_seeded": found["seeded"],
        "defects_caught": found["caught"],
        "defects_missed": len(found["missed"]),
        "false_positives": len(found["false_positives"]),
        "gates_fired": list(validation.gates),
        "seconds_validate": seconds,
    }


def fault_run(folder: Path, results=fault_results) -> dict:
    rows = results(folder)
    return {
        "faults_injected": len(rows),
        "faults_detected": sum(row["detected"] == "Yes" for row in rows),
        "faults": {row["fault"]: {"expected_checks": row["expected_checks"], "failed_checks": row["failed_checks"]} for row in rows},
    }


def pay_people(run: PayRun) -> dict:
    """People processed, and how many of them get exactly the amount in the approved file."""
    people = sum(line.line_number is not None for line in run.lines)
    matching = matching_approved(run.lines)
    return {
        "people_processed": people,
        "matching_approved_file": matching,
        "share_matching_percent": round(100 * matching / people, 1),
    }


def pay_clean_run(folder: Path) -> dict:
    run = PayRun(load_run(folder))
    outcome, seconds = timed(lambda: finish(run))
    recon = outcome.reconciliation
    return {
        **pay_people(run),
        "lines_open": len(run.open_lines),
        "total_pay": str(run.journal.lines[-1].credit),
        "journal_lines": len(run.journal.lines),
        "reconciliation_status": recon.status,
        "residual_difference": str(sum((abs(line.difference) for line in recon.lines), Decimal("0.00"))),
        "seconds_calculate_to_reconcile": seconds,
    }


def pay_exceptions_run(folder: Path) -> dict:
    run = PayRun(load_run(folder))
    _, seconds = timed(run.calculate)
    found = pay_score(run.lines, tables.read_table(folder / pay_files.SEEDED_CASES))
    return {
        **pay_people(run),
        "codes_seeded": found["seeded"],
        "codes_caught": found["caught"],
        "codes_missed": len(found["missed"]),
        "false_alarms": len(found["false_alarms"]),
        "lines_open": len(run.open_lines),
        "seconds_calculate": seconds,
    }


def pay_review_run(folder: Path, review_folder: Path) -> dict:
    run = PayRun(load_run(folder))
    run.calculate()
    before = len(run.open_lines)
    review = apply_review(run, review_folder)
    return {
        "lines_open_before": before,
        "lines_open_after": len(run.open_lines),
        "suggestions": dict(Counter(row["status"] for row in review.suggestions)),
        "decisions": dict(Counter(row["status"] for row in review.decisions)),
    }


def pay_rules(tests: dict, mutations: dict) -> dict:
    """The second example, docs/PAY_RULES.md. Its tests and mutations are part of the totals above."""
    data = ROOT / "data" / "pay"
    volume_folder = OUT / "pay_volume"
    seeded, generate_seconds = timed(lambda: pay_volume.generate(volume_folder))
    command = "uv run python -m pay_reference"
    return {
        "clean_sample": {
            "command": f"{command} run --data data/pay/clean --out out/pay_clean",
            **pay_clean_run(data / "clean"),
        },
        "exceptions_sample": {
            "command": f"{command} run --data data/pay/exceptions --out out/pay_exceptions",
            **pay_exceptions_run(data / "exceptions"),
        },
        "review_sample": {
            "command": f"{command} run --data data/pay/exceptions --review data/pay/review --out out/pay_review",
            **pay_review_run(data / "exceptions", data / "review"),
        },
        "volume_generation": {
            "command": f"{command} generate --out out/pay_volume",
            "seed": pay_volume.DEFAULT_SEED,
            "seeded_codes": seeded,
            "seconds": generate_seconds,
        },
        "volume_clean": {
            "command": f"{command} run --data out/pay_volume/clean --out out/pay_volume/clean_result",
            **pay_clean_run(volume_folder / "clean"),
        },
        "volume_exceptions": {
            "command": f"{command} run --data out/pay_volume/exceptions --out out/pay_volume/exceptions_result",
            **pay_exceptions_run(volume_folder / "exceptions"),
        },
        "fault_injection_clean_sample": {
            "command": f"{command} faults --data data/pay/clean --out out/pay_faults",
            **fault_run(data / "clean", pay_fault_results),
        },
        "fault_injection_volume": {
            "command": f"{command} faults --data out/pay_volume/clean --out out/pay_volume/faults",
            **fault_run(volume_folder / "clean", pay_fault_results),
        },
        "tests": {"command": "uv run pytest reference/tests/pay", **tests},
        "mutation_check": {"command": "uv run python tools/mutation_check.py", **mutations},
    }


def test_run() -> tuple[dict, dict]:
    """All tests, and the pay rule tests among them."""
    report = OUT / "junit.xml"
    _, seconds = timed(
        lambda: subprocess.run(
            [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", f"--junitxml={report}"],
            cwd=ROOT, capture_output=True, check=False,
        )
    )
    cases = list(ElementTree.parse(report).getroot().iter("testcase"))

    def count(cases: list) -> dict:
        failed = sum(case.find("failure") is not None or case.find("error") is not None for case in cases)
        skipped = sum(case.find("skipped") is not None for case in cases)
        return {"tests": len(cases), "passed": len(cases) - failed - skipped, "failed": failed, "skipped": skipped}

    return {**count(cases), "seconds": seconds}, count([c for c in cases if ".tests.pay." in c.get("classname")])


def mutation_run() -> tuple[dict, dict]:
    """All mutations, and those of the pay rules among them."""
    report, seconds = timed(mutation_check.run)

    def count(results: list[dict]) -> dict:
        survivors = [r["mutation"] for r in results if not r["killed"]]
        return {"mutations": len(results), "killed": len(results) - len(survivors), "survivors": survivors}

    pay_results = [r for r in report["results"] if r["package"] == "pay_reference"]
    return {**count(report["results"]), "seconds": seconds}, count(pay_results)


def main() -> int:
    OUT.mkdir(exist_ok=True)
    volume_folder = OUT / "volume"
    seeded, generate_seconds = timed(lambda: volume.generate(volume_folder))
    (tests, pay_tests), (mutations, pay_mutations) = test_run(), mutation_run()
    impact = {
        "how_to_reproduce": "uv run python tools/impact_report.py",
        "python": platform.python_version(),
        "clean_sample": {
            "command": "uv run python -m obm_reference run --data data/clean --out out/clean",
            **clean_run(ROOT / "data" / "clean"),
        },
        "defect_sample": {
            "command": "uv run python -m obm_reference run --data data/defects --out out/defects",
            **defect_run(ROOT / "data" / "defects"),
        },
        "volume_generation": {
            "command": "uv run python -m obm_reference generate --out out/volume",
            "seed": volume.DEFAULT_SEED,
            "seeded_defect_records": seeded,
            "seconds": generate_seconds,
        },
        "volume_clean": {
            "command": "uv run python -m obm_reference run --data out/volume/clean --out out/volume/clean_result",
            **clean_run(volume_folder / "clean"),
        },
        "volume_defects": {
            "command": "uv run python -m obm_reference run --data out/volume/defects --out out/volume/defects_result",
            **defect_run(volume_folder / "defects"),
        },
        "fault_injection_clean_sample": {
            "command": "uv run python -m obm_reference faults --data data/clean --out out/faults",
            **fault_run(ROOT / "data" / "clean"),
        },
        "fault_injection_volume": {
            "command": "uv run python -m obm_reference faults --data out/volume/clean --out out/volume/faults",
            **fault_run(volume_folder / "clean"),
        },
        "tests": {"command": "uv run pytest", **tests},
        "mutation_check": {"command": "uv run python tools/mutation_check.py", **mutations},
        "pay_rules": pay_rules(pay_tests, pay_mutations),
    }
    path = ROOT / "docs" / "impact.json"
    path.write_text(json.dumps(impact, indent=2) + "\n", encoding="utf-8", newline="\n")
    fault_sections = ("fault_injection_clean_sample", "fault_injection_volume")
    pay = impact["pay_rules"]
    for title, part in (("", {k: v for k, v in impact.items() if k != "pay_rules"}), ("pay_rules ", pay)):
        print(title + json.dumps({k: v for k, v in part.items() if k not in fault_sections}, indent=2))
        for name in fault_sections:
            print(f"{title}{name}: {part[name]['faults_detected']} of {part[name]['faults_injected']} detected")
    print(f"Wrote {path}")
    healthy = (
        impact["tests"]["failed"] == 0
        and not impact["mutation_check"]["survivors"]
        and all(part[name]["faults_detected"] == part[name]["faults_injected"] for part in (impact, pay) for name in fault_sections)
        and all(impact[name]["defects_missed"] == 0 and impact[name]["false_positives"] == 0 for name in ("defect_sample", "volume_defects"))
        and all(pay[name]["codes_missed"] == 0 and pay[name]["false_alarms"] == 0 for name in ("exceptions_sample", "volume_exceptions"))
    )
    return 0 if healthy else 1


if __name__ == "__main__":
    sys.exit(main())
