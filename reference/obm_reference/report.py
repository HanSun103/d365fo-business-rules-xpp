"""Write the results of a run as CSV and JSON."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

from .batch import RunResult
from .tables import write_table

ROW_FIELDS = ["line_number", "status", "codes"]
RECON_FIELDS = ["check", "main_account", "department", "party", "expected", "posted", "difference"]


def summarize(result: RunResult) -> dict:
    validation = result.batch.validation
    summary = {
        "legal_entity": result.batch.data.settings.legal_entity,
        "cutover_date": result.batch.data.settings.cutover_date.isoformat(),
        "trial_balance_rows": _status_counts(validation.trial_balance),
        "open_item_rows": _status_counts(validation.open_items),
        "totals": {name: str(value) for name, value in asdict(validation.totals).items()},
        "gates": list(validation.gates),
        "batch_passed": validation.passed,
    }
    if result.reconciliation is not None:
        recon = result.reconciliation
        summary["journal_lines"] = {name: len(j.lines) for name, j in result.batch.journals.items()}
        summary["ledger_entries"] = len(result.books.ledger)
        summary["party_transactions"] = len(result.books.parties)
        summary["reconciliation"] = {
            "status": recon.status,
            "lines": len(recon.lines),
            "differences": len(recon.differences),
            "residual": str(sum((abs(line.difference) for line in recon.lines), Decimal(0))),
            "unposted_journals": recon.unposted_journals,
        }
    return summary


def write_results(result: RunResult, out: Path) -> dict:
    validation = result.batch.validation
    write_table(out / "trial_balance_results.csv", _row_results(validation.trial_balance), ROW_FIELDS)
    write_table(out / "open_item_results.csv", _row_results(validation.open_items), ROW_FIELDS)
    if result.reconciliation is not None:
        journal_lines = [
            {"journal": name, **asdict(line)} for name, j in result.batch.journals.items() for line in j.lines
        ]
        write_table(out / "journal_lines.csv", journal_lines)
        write_table(out / "ledger_entries.csv", [asdict(e) for e in result.books.ledger])
        write_table(out / "party_transactions.csv", [asdict(t) for t in result.books.parties])
        recon_lines = [{**asdict(line), "difference": line.difference} for line in result.reconciliation.lines]
        write_table(out / "reconciliation.csv", recon_lines, RECON_FIELDS)
    summary = summarize(result)
    write_summary(summary, out)
    return summary


def write_summary(summary: dict, out: Path) -> None:
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")


def _status_counts(results) -> dict[str, int]:
    counts = Counter(r.status for r in results)
    return {"rows": len(results), **dict(sorted(counts.items()))}


def _row_results(results) -> list[dict]:
    return [{"line_number": r.line_number, "status": r.status, "codes": r.code_text} for r in results]
