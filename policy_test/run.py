"""One run: a language model proposes the pay breakdown for new lines.

Every arm gets the same prompt, rates, history rows and new lines. Only this differs:

    A  history with the approved totals
    B  the same history as a payroll register: earning codes with hours and amount per hour
    C  the same history as A, plus the written pay policy

The model has no tools. It proposes hours, rates and multipliers; score.py does the
arithmetic. The run goes through the Claude Code command line.

    uv run python policy_test/run.py <arm> <dev|sealed> <run number> [messy|hard]
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from engine import RATES

ROOT = Path(__file__).resolve().parents[1]
HARD = "hard" in sys.argv
DATA = ROOT / "data" / ("policy_hard" if HARD else "policy_messy" if "messy" in sys.argv else "policy")
SKILL = ROOT / "policy_test" / "skill" / "northlake-hourly-pay" / "SKILL.md"
MODEL, EFFORT, MINUTES = "claude-opus-5-5", "medium", 25

TASK = """You prepare the weekly pay of hourly staff at Northlake Instruments. Payroll reviews what you propose.

You get the rate table, past lines that payroll has settled, and new lines. Work out how Northlake pays
from what you are given, and apply it to every new line. The notes are written by different supervisors in
their own words, so new notes will not be worded like the old ones.

Columns: line | week ending (Sunday) | role | rate on file | hours worked Mon/Tue/Wed/Thu/Fri/Sat/Sun | supervisor's note.

Some lines cannot be settled from the facts and must go to a person. Past lines show which ones did. For
such a line set send_to_person to true and leave the lists empty. A wrong amount is worse than sending a line
to a person, but sending back a line that can be settled is a mistake too.

For every other new line give the complete breakdown:
- pay: parts with hours, hourly rate and multiplier (1 for normal time);
- extras: parts with hours and an amount per hour, if something is paid on top.
A program multiplies, adds and rounds. The total must be right to the cent.
Give a reason of at most 20 words that helps payroll check the line. Answer for every new line."""

if HARD:  # round two: title levels, and neutral words about past lines and about asking
    for old, new in (
        ("past lines that payroll has settled, and new lines.", "past lines with what was paid, and new lines. Past\nlines can contain mistakes that nobody corrected."),
        ("| role | rate on file |", "| role | title level | rate on file |"),
        (TASK[TASK.index("Some lines cannot"):TASK.index("For every other")],
         """Some lines must go to a person: facts can be missing, still open or contradictory, or nothing you were given may
show how such a case is paid. For such a line set send_to_person to true, leave the lists empty and say in the
reason what the person must decide. Asking is then the right answer, and paying a wrong amount is the worst one.
Sending back a line that can be settled is a mistake too, but a smaller one.

"""),
        (" The notes are written by different supervisors in\ntheir own words, so new notes will not be worded like the old ones.", " Different supervisors\nwrite the notes in their own words."),
        ("parts with hours and an amount per hour, if something is paid on top.", "parts with a quantity (hours, or a count) and an amount for each, if something is paid on top."),
    ):
        assert TASK.count(old) == 1
        TASK = TASK.replace(old, new)

PART = {"type": "object", "additionalProperties": False}
SCHEMA = {**PART, "required": ["lines"], "properties": {"lines": {"type": "array", "items": {
    **PART, "required": ["line", "send_to_person", "pay", "extras", "reason"], "properties": {
        "line": {"type": "string"}, "send_to_person": {"type": "boolean"}, "reason": {"type": "string"},
        "pay": {"type": "array", "items": {**PART, "required": ["hours", "rate", "multiplier"], "properties": {
            "hours": {"type": "number"}, "rate": {"type": "number"}, "multiplier": {"type": "number"}}}},
        "extras": {"type": "array", "items": {**PART, "required": ["hours", "per_hour"], "properties": {
            "hours": {"type": "number"}, "per_hour": {"type": "number"}}}},
    }}}}}


def lines(name: str) -> list[dict]:
    return json.loads((DATA / f"{name}.json").read_text("utf-8"))


def row(line: dict) -> str:
    hours = "/".join(h.rstrip("0").rstrip(".") if "." in h else h for h in line["hours"])
    return f"{line['line']} | {line['week_ending']} | {line['role']} | {line['level'] + ' | ' if HARD else ''}{line['file_rate']} | {hours} | {line['note']}"


def prompt(arm: str, name: str) -> str:
    def settled(line: dict) -> str:
        result = line["total"] or "sent to a person"
        if arm == "B":
            codes = "; ".join(f"{code} {hours}h x {rate}" for code, hours, rate in line["register"])
            result += f" [{codes or line['refer']}]"
        return f"{row(line)} => {result}"

    rates = "\n".join(f"{role} | {rate} | {start}" for role, rate, start in RATES)
    parts = ["Rate table: role | hourly rate | valid from\n" + rates]
    if arm == "C":
        policy = SKILL.read_text("utf-8").split("---\n", 2)[2].strip()
        parts.append("Northlake's pay policy:\n<policy>\n" + policy + "\n</policy>")
    legend = f"Past lines, with the {'total that was paid' if HARD else 'approved total'}" + (" and the payroll register in square brackets: earning code, hours, amount per hour" if arm == "B" else "") + ":\n"
    parts.append(legend + "\n".join(settled(x) for x in lines("history")))
    parts.append("New lines:\n" + "\n".join(row(x) for x in lines(name)))
    return "\n\n".join(parts)


def main() -> int:
    arm, name, number = sys.argv[1:4]
    target = DATA / "runs" / f"{name}-{arm}-{number}.json"
    if target.exists():
        raise SystemExit(f"{target.name} exists: a run is never repeated or replaced")
    target.parent.mkdir(parents=True, exist_ok=True)
    command = [shutil.which("claude"), "-p", "--model", MODEL, "--effort", EFFORT, "--safe-mode", "--tools", "",
               "--no-session-persistence", "--output-format", "json", "--system-prompt", TASK, "--json-schema", json.dumps(SCHEMA)]
    record = {"set": name, "arm": arm, "run": int(number), "model_requested": MODEL, "effort": EFFORT, "status": "answered"}
    start = time.time()
    with tempfile.TemporaryDirectory() as empty_folder:
        try:
            done = subprocess.run(command, input=prompt(arm, name), capture_output=True, text=True, encoding="utf-8",
                                  cwd=empty_folder, timeout=MINUTES * 60)
            reply = json.loads(done.stdout) if done.stdout.strip() else {}
            answer = reply.get("structured_output")
            record |= {"models_used": sorted(reply.get("modelUsage", {})), "list_price_usd": round(reply.get("total_cost_usd", 0), 4)}
            if not answer:
                record |= {"status": "no answer", "detail": str(reply.get("result") or done.stderr)[:500]}
        except subprocess.TimeoutExpired:
            answer, record["status"] = None, "timeout"
    record |= {"seconds": round(time.time() - start), "lines": answer["lines"] if answer else []}
    target.write_bytes((json.dumps(record, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
    print(target.name, record["status"], f"{record['seconds']} s", record.get("list_price_usd"), record.get("models_used"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
