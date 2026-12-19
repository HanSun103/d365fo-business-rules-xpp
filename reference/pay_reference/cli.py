"""Command line: calculate a pay run, inject faults, or generate the volume scenario."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from obm_reference.tables import read_table, write_table

from . import files, volume
from .faults import FAULTS, detected, run_with_fault
from .loader import load_run
from .model import RECONCILED
from .report import summarize, write_json, write_results
from .review import apply_review
from .run import PayRun, finish
from .seeding import score


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pay_reference", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    run_parser = commands.add_parser("run", help="calculate, journalize, post and reconcile a data folder")
    run_parser.add_argument("--data", type=Path, required=True)
    run_parser.add_argument("--review", type=Path, help="folder with suggestions.csv and decisions.csv")
    run_parser.add_argument("--out", type=Path, required=True)

    faults_parser = commands.add_parser("faults", help="inject each fault and show which checks catch it")
    faults_parser.add_argument("--data", type=Path, required=True)
    faults_parser.add_argument("--out", type=Path, required=True)

    generate = commands.add_parser("generate", help="write the volume scenario, clean and with seeded exceptions")
    generate.add_argument("--out", type=Path, required=True)
    generate.add_argument("--seed", type=int, default=volume.DEFAULT_SEED)
    generate.add_argument("--employees", type=int, default=2000)

    args = parser.parse_args(argv)
    if args.command == "generate":
        seeded = volume.generate(args.out, args.seed, args.employees)
        print(f"Wrote {args.out / 'clean'} and {args.out / 'exceptions'} ({seeded} seeded codes)")
        return 0
    if args.command == "faults":
        return _faults(args.data, args.out)
    return _run(args.data, args.out, args.review)


def fault_results(data_folder: Path) -> list[dict]:
    data = load_run(data_folder)
    rows = []
    for fault in FAULTS:
        result = run_with_fault(data, fault)
        rows.append(
            {
                "fault": fault.name,
                "description": fault.description,
                "expected_checks": ";".join(sorted(fault.expected_checks)),
                "failed_checks": ";".join(sorted(result.failed_checks)),
                "differences": len(result.differences),
                "status": result.status,
                "detected": "Yes" if detected(fault, result) else "No",
            }
        )
    return rows


def _faults(data_folder: Path, out: Path) -> int:
    rows = fault_results(data_folder)
    write_table(out / "faults.csv", rows)
    for row in rows:
        print(f"  {row['fault']:17} detected {row['detected']:4} by {row['failed_checks']}")
    caught = sum(row["detected"] == "Yes" for row in rows)
    print(f"{caught} of {len(rows)} faults detected by exactly the expected checks. Details in {out / 'faults.csv'}")
    return 0 if caught == len(rows) else 1


def _run(data_folder: Path, out: Path, review_folder: Path | None) -> int:
    run = PayRun(load_run(data_folder))
    run.calculate()
    seeded_file = data_folder / files.SEEDED_CASES
    found = score(run.lines, read_table(seeded_file)) if seeded_file.exists() else None
    review = apply_review(run, review_folder) if review_folder else None
    outcome = finish(run)
    write_results(outcome, out, review)
    summary = summarize(outcome)
    if found:
        summary["seeded_cases"] = found
    if review:
        summary["review"] = {
            "suggestions": dict(Counter(row["status"] for row in review.suggestions)),
            "decisions": dict(Counter(row["status"] for row in review.decisions)),
        }
    write_json(out / "summary.json", summary)
    _print(summary, out)
    return 0 if summary["status"] == RECONCILED else 1


def _print(summary: dict, out: Path) -> None:
    def counts(values: dict) -> str:
        return ", ".join(f"{name} {count}" for name, count in values.items()) or "none"

    print(f"Pay run {summary['run']}, {' to '.join(summary['period'])}")
    print(f"  Lines:           {counts(summary['lines'])}")
    print(f"  Codes:           {counts(summary['codes'])}")
    print(f"  Match the file:  {summary['matching_approved']} of {summary['people']} people to the cent")
    print(f"  Calculated {summary['total_calculated']} / approved file {summary['total_approved_file']}")
    if "seeded_cases" in summary:
        found = summary["seeded_cases"]
        print(
            f"  Seeded codes:    {found['seeded']} seeded, {found['caught']} caught, "
            f"{len(found['missed'])} missed, {len(found['false_alarms'])} false alarms"
        )
    if "review" in summary:
        print(f"  Suggestions:     {counts(summary['review']['suggestions'])}")
        print(f"  Decisions:       {counts(summary['review']['decisions'])}")
    if "journal" in summary:
        recon = summary["reconciliation"]
        print(f"  Journal {summary['journal']['name']}: {counts(summary['journal']['pay_per_department'])}")
        print(f"  Reconciliation:  {recon['status']}, {recon['differences']} differences in {recon['lines']} lines")
    else:
        print(f"  No journal:      {summary['no_journal']}")
    print(f"  Results in {out}")
