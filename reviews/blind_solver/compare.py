"""Compare the blind solver's answers with the Python reference, line by line."""

from __future__ import annotations

import csv
import sys
from decimal import Decimal
from pathlib import Path

from obm_reference.batch import run
from obm_reference.loader import load_dataset
from pay_reference.loader import load_run
from pay_reference.run import PayRun

ROOT = Path(__file__).resolve().parents[2]
ANSWERS = Path(__file__).resolve().parent / "answers"


def answers(name: str) -> list[dict[str, str]]:
    with open(ANSWERS / name, encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def money(value) -> Decimal | None:
    return None if value in ("", None) else Decimal(value).quantize(Decimal("0.01"))


def zero(value) -> Decimal:
    return money(value) or Decimal("0.00")


def pairs():
    """(what, the solver's lines, our lines)."""
    for name in ("clean", "defects"):
        result = run(load_dataset(ROOT / "data" / name))
        checked = result.batch.validation
        yield (f"migration rows, {name}",
               [(a["file"], int(a["line_number"]), a["status"], a["codes"]) for a in answers(f"migration_{name}_rows.csv")],
               [(file, r.line_number, r.status, r.code_text) for file, rows in
                (("trial_balance", checked.trial_balance), ("open_items", checked.open_items)) for r in rows])
        gates = next(a["gates"] for a in answers("migration_gates.csv") if a["run"] == name)
        yield f"migration batch rules, {name}", [gates], [";".join(checked.gates)]
        if name == "clean":
            yield ("migration ledger journal",
                   [(a["main_account"], a["department"], zero(a["debit"]), zero(a["credit"])) for a in answers("migration_clean_ledger.csv")],
                   [(x.account, x.department, x.debit, x.credit) for x in result.batch.journals["Ledger"].lines])
            yield ("customer and vendor balances",
                   [(a["party_type"], a["party"], money(a["expected"])) for a in answers("migration_clean_parties.csv") if a["party_type"] != "Control" and a["party_type"] != "Clearing"],
                   [(x.check, x.party, x.expected) for x in result.reconciliation.lines if x.party])
    for name in ("clean", "exceptions"):
        pay = PayRun(load_run(ROOT / "data" / "pay" / name))
        yield (f"pay lines, {name}",
               [(int(a["line_number"] or 0), a["employee"], a["codes"], a["rule"], money(a["calculated"]), a["status"]) for a in answers(f"pay_{name}_lines.csv")],
               [(x.line_number or 0, x.employee, x.code_text, x.rule.rule if x.rule else "", x.calculated, x.status) for x in pay.calculate()])
        if name == "clean":
            yield ("pay journal",
                   [(a["account"], a["department"], zero(a["debit"]), zero(a["credit"])) for a in answers("pay_clean_journal.csv")],
                   [(x.account, x.department, x.debit, x.credit) for x in pay.create_journal().lines])


def main() -> int:
    different = False
    for what, theirs, ours in pairs():
        same = sorted(map(repr, theirs)) == sorted(map(repr, ours))
        different |= not same
        print(f"{'same     ' if same else 'DIFFERENT'} {what} ({len(ours)})")
    return 1 if different else 0


if __name__ == "__main__":
    sys.exit(main())
