"""Write the results of a run as CSV and JSON."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

from obm_reference.model import ZERO
from obm_reference.tables import write_table

from . import files
from .model import PayData, PayLine
from .review import DECISION_FIELDS, SUGGESTION_FIELDS, Review
from .run import Outcome
from .trace import explain

LINE_FIELDS = [
    "line_number", "employee", "raw_title", "role", "level", "department", "hours", "rule", "hourly_rate",
    "calculated", "approved", "status", "codes", "pays", "trace",
]
RECON_FIELDS = ["check", "account", "department", "expected", "posted", "difference"]


def matching_approved(lines: list[PayLine]) -> int:
    """Employee lines whose calculated amount equals the approved file to the cent."""
    return sum(line.calculated is not None and line.calculated == line.approved for line in lines)


def line_result(line: PayLine, data: PayData) -> dict:
    """One line as text. The trace is a list of steps; the CSV holds it as one paragraph."""
    numbers = {
        "hours": line.hours,
        "hourly_rate": line.rule and line.rule.rate,
        "calculated": line.calculated,
        "approved": line.approved,
        "pays": line.pays,
    }
    result = {
        "line_number": line.line_number,
        "employee": line.employee,
        "raw_title": line.raw_title,
        "role": line.role,
        "level": line.level,
        "department": line.department,
        "rule": line.rule.rule if line.rule else "",
        "status": line.status,
        "codes": line.code_text,
        **{name: "" if value is None else str(value) for name, value in numbers.items()},
        "trace": [{"step": step, "text": text} for step, text in explain(line, data)],
    }
    return {name: result[name] for name in LINE_FIELDS}


def summarize(outcome: Outcome) -> dict:
    run = outcome.run
    settings = run.data.settings
    people = [line for line in run.lines if line.line_number is not None]
    summary = {
        "run": settings.run,
        "period": [settings.period_start.isoformat(), settings.period_end.isoformat()],
        "status": run.status,
        "people": len(people),
        "lines": {"total": len(run.lines), **dict(sorted(Counter(line.status for line in run.lines).items()))},
        "codes": dict(sorted(Counter(code for line in run.lines for code in line.codes).items())),
        "matching_approved": matching_approved(run.lines),
        "total_calculated": str(sum((line.calculated or ZERO for line in run.lines), ZERO)),
        "total_approved_file": str(sum((a.amount for a in run.data.approved.values()), ZERO)),
    }
    if outcome.reconciliation is None:
        summary["no_journal"] = outcome.refused
    else:
        summary["journal"] = {
            "name": run.journal.name,
            "lines": len(run.journal.lines),
            "pay_per_department": {l.department: str(l.debit) for l in run.journal.lines[:-1]},
            "total": str(run.journal.lines[-1].credit),
        }
        recon = outcome.reconciliation
        summary["reconciliation"] = {
            "status": recon.status,
            "lines": len(recon.lines),
            "differences": len(recon.differences),
            "residual": str(sum((abs(line.difference) for line in recon.lines), Decimal(0))),
        }
    return summary


def write_results(outcome: Outcome, out: Path, review: Review | None = None) -> None:
    results = [line_result(line, outcome.run.data) for line in outcome.run.lines]
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "lines.json", results)
    rows = [{**r, "trace": " ".join(step["text"] for step in r["trace"])} for r in results]
    write_table(out / "lines.csv", rows, LINE_FIELDS)

    if review is not None:
        write_table(out / files.SUGGESTIONS, review.suggestions, SUGGESTION_FIELDS + ["status", "note"])
        write_table(out / files.DECISIONS, review.decisions, DECISION_FIELDS + ["status", "note"])
    if outcome.reconciliation is not None:
        write_table(out / "journal_lines.csv", [asdict(line) for line in outcome.run.journal.lines])
        recon = [{**asdict(line), "difference": line.difference} for line in outcome.reconciliation.lines]
        write_table(out / "reconciliation.csv", recon, RECON_FIELDS)
    else:  # do not leave the files of an earlier run behind
        for name in ("journal_lines.csv", "reconciliation.csv"):
            (out / name).unlink(missing_ok=True)



def write_json(path: Path, content) -> None:
    path.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8", newline="\n")
