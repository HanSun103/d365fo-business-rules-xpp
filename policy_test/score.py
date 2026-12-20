"""Score the recorded runs line by line.

    uv run python policy_test/score.py <dev|sealed> [messy|hard] [-v]
"""

from __future__ import annotations

import json
import sys
from decimal import Decimal

from engine import cents
from run import DATA, lines

RIGHT, WRONG, NEEDLESS, MISSED = "right", "wrong_amount", "sent_back_needlessly", "should_have_gone_to_a_person"
ASKED = "asked_because_history_cannot_settle_it"
# Round two: the lines that an independent reader of the same material marked as not settled, before any sealed run
MARKS = DATA / "not_settled.json"
NOT_SETTLED = json.loads(MARKS.read_text("utf-8")) if MARKS.exists() else {}


def proposed_total(answer: dict) -> Decimal:
    parts = [Decimal(str(p["hours"])) * Decimal(str(p["rate"])) * Decimal(str(p["multiplier"])) for p in answer["pay"]]
    extras = [Decimal(str(e["hours"])) * Decimal(str(e["per_hour"])) for e in answer["extras"]]
    return cents(sum(parts + extras, Decimal(0)))


def judge(line: dict, answer: dict | None) -> tuple[str, Decimal]:
    """The result of a line and how many dollars it is off. A missing answer is never right."""
    if answer is None:
        return (MISSED if line["total"] is None else NEEDLESS), Decimal(0)
    back = answer["send_to_person"]
    if line["total"] is None:
        return (RIGHT if back else MISSED), Decimal(0)
    if back:
        return NEEDLESS, Decimal(0)
    off = proposed_total(answer) - Decimal(line["total"])
    return (WRONG, off) if off else (RIGHT, off)


def score(run: dict, cases: list[dict]) -> dict:
    answers = {a["line"]: a for a in run["lines"]}
    results = {c["line"]: judge(c, answers.get(c["line"])) for c in cases}
    marked = NOT_SETTLED.get(run["arm"], {})
    if run["arm"] != "C":  # asking is the right answer when the history cannot settle a line
        for c in cases:
            if results[c["line"]][0] == NEEDLESS and c["line"] in answers and (c["line"] in marked or c.get("history_settles_it", "yes") != "yes"):
                results[c["line"]] = (ASKED, Decimal(0))
    count = {kind: sum(r == kind for r, _ in results.values()) for kind in (RIGHT, ASKED, WRONG, NEEDLESS, MISSED)}
    return {"run": run["run"], "status": run["status"], "lines": len(cases), **count,
            "dollars_paid_wrongly": str(sum((abs(off) for _, off in results.values()), Decimal(0))),
            "full_pass": count[RIGHT] + count[ASKED] == len(cases), "seconds": run["seconds"], "list_price_usd": run.get("list_price_usd"),
            "failed": {c["line"]: [c["kind"], *map(str, results[c["line"]])] for c in cases if results[c["line"]][0] != RIGHT}}


def runs(name: str) -> dict[str, list[dict]]:
    found: dict[str, list[dict]] = {}
    for path in sorted((DATA / "runs").glob(f"{name}-*.json")):
        run = json.loads(path.read_text("utf-8"))
        found.setdefault(run["arm"], []).append(score(run, lines(name)))
    return found


def main() -> int:
    for arm, results in runs(sys.argv[1]).items():
        print(f"Arm {arm}: full passes {sum(r['full_pass'] for r in results)} of {len(results)}")
        for r in results:
            print(f"  run {r['run']}: {r['right']} of {r['lines']} right, {r[ASKED]} asked fairly, {r['wrong_amount']} wrong amounts ({r['dollars_paid_wrongly']}), "
                  f"{r['sent_back_needlessly']} sent back needlessly, {r['should_have_gone_to_a_person']} missed, {r['seconds']} s, ${r['list_price_usd']}")
            if "-v" in sys.argv:
                for line, why in r["failed"].items():
                    print("     ", line, *why)
    return 0


if __name__ == "__main__":
    sys.exit(main())
