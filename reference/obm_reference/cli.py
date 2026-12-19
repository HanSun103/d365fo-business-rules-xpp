"""Command line: run a data folder, inject posting faults, or generate the volume scenario."""

from __future__ import annotations

import argparse
from pathlib import Path

from . import tables, volume
from .batch import run
from .faults import FAULTS, detected, run_with_fault
from .loader import load_dataset
from .reconciliation import RECONCILED
from .report import write_results, write_summary
from .seeding import score


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="obm_reference", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    run_parser = commands.add_parser("run", help="validate, journalize, post and reconcile a data folder")
    run_parser.add_argument("--data", type=Path, required=True)
    run_parser.add_argument("--out", type=Path, required=True)

    faults_parser = commands.add_parser("faults", help="inject each posting fault and show which checks catch it")
    faults_parser.add_argument("--data", type=Path, required=True)
    faults_parser.add_argument("--out", type=Path, required=True)

    generate = commands.add_parser("generate", help="write the volume scenario, clean and with seeded defects")
    generate.add_argument("--out", type=Path, required=True)
    generate.add_argument("--seed", type=int, default=volume.DEFAULT_SEED)
    generate.add_argument("--trial-balance-rows", type=int, default=200)
    generate.add_argument("--open-items", type=int, default=5000)

    args = parser.parse_args(argv)
    if args.command == "generate":
        seeded = volume.generate(args.out, args.seed, args.trial_balance_rows, args.open_items)
        print(f"Wrote {args.out / 'clean'} and {args.out / 'defects'} ({seeded} seeded defects)")
        return 0
    if args.command == "faults":
        return _faults(args.data, args.out)
    return _run(args.data, args.out)


def fault_results(data_folder: Path) -> list[dict]:
    data = load_dataset(data_folder)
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
    tables.write_table(out / "faults.csv", rows)
    for row in rows:
        print(f"  {row['fault']:22} detected {row['detected']:4} by {row['failed_checks']}")
    caught = sum(row["detected"] == "Yes" for row in rows)
    print(f"{caught} of {len(rows)} faults detected by exactly the expected checks. Details in {out / 'faults.csv'}")
    return 0 if caught == len(rows) else 1


def _run(data_folder: Path, out: Path) -> int:
    result = run(load_dataset(data_folder))
    summary = write_results(result, out)
    seeded_file = data_folder / tables.SEEDED_DEFECTS
    if seeded_file.exists():
        found = score(result.batch.validation, tables.read_table(seeded_file))
        summary["seeded_defects"] = found
        write_summary(summary, out)
    print(f"Batch {summary['legal_entity']} at {summary['cutover_date']} from {data_folder}")
    for label, counts in (("Trial balance", summary["trial_balance_rows"]), ("Open items", summary["open_item_rows"])):
        print(f"  {label + ':':15}" + ", ".join(f"{name} {count}" for name, count in counts.items()))
    totals = summary["totals"]
    print(f"  Debit {totals['debit']} / credit {totals['credit']}")
    print(f"  Customers {totals['customer_items']} against control {totals['customer_control']}")
    print(f"  Vendors {totals['vendor_items']} against control {totals['vendor_control']}")
    if "seeded_defects" in summary:
        print(
            f"  Seeded defects: {found['seeded']} seeded, {found['caught']} caught, "
            f"{len(found['missed'])} missed, {len(found['false_positives'])} findings that were not seeded"
        )
    if not summary["batch_passed"]:
        print(f"  Gates fired: {', '.join(summary['gates'])}. No journals were created.")
        return 1
    recon = summary["reconciliation"]
    print("  Journal lines: " + ", ".join(f"{name} {count}" for name, count in summary["journal_lines"].items()))
    outcome = "Reconciled" if recon["status"] == RECONCILED else "differences remain, batch stays " + recon["status"]
    print(f"  Reconciliation: {outcome}, {recon['differences']} differences in {recon['lines']} lines")
    print(f"  Results in {out}")
    return 0 if recon["status"] == RECONCILED else 1
