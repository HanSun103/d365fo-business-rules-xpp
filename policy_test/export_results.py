"""Write docs/policy_results.json from the recorded runs. Nothing is typed in by hand.

    uv run python policy_test/export_results.py            write the file
    uv run python policy_test/export_results.py --check    fail if it is out of date
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "docs" / "policy_results.json"
SETS = {"clean": "", "messy_round_1": "messy", "messy_round_2": "hard"}
EXAMPLES = {
    "A rule had changed": ("U015", "Since November, three shifts in a row are enough for acting pay. Most past lines show the older rule, five."),
    "Nobody wrote it down": ("U005", "The week contains Family Day. Holiday pay depends on earlier weeks, so a person decides."),
    "AI asked a person": ("U001", "Standby pays 35.00 a day. No past line shows it, so asking was the right thing to do without the rules."),
}
KEEP = ("run", "right", "asked_because_history_cannot_settle_it", "wrong_amount", "sent_back_needlessly",
        "should_have_gone_to_a_person", "dollars_paid_wrongly", "full_pass", "seconds", "list_price_usd")


def load(option: str):
    """run.py picks its data folder when it is imported, so import it again for every set."""
    for name in ("run", "score"):
        sys.modules.pop(name, None)
    sys.argv = [sys.argv[0], option]
    import score

    return score


def example(score, label: str, number: str, why: str) -> dict:
    case = next(x for x in score.lines("sealed") if x["line"] == number)
    answers = {}
    for arm in "ABC":
        answers[arm] = []
        for path in sorted((score.DATA / "runs").glob(f"sealed-{arm}-*.json")):
            given = next(a for a in json.loads(path.read_text("utf-8"))["lines"] if a["line"] == number)
            answers[arm].append({"paid": None if given["send_to_person"] else str(score.proposed_total(given)),
                                 "right": score.judge(case, given)[0] == score.RIGHT, "reason": given["reason"]})
    return {"label": label, "line": number, "role": case["role"], "week_ending": case["week_ending"], "hours": case["hours"],
            "note": case["note"], "right_total": case["total"], "why": why, "answers": answers}


def causes(score) -> dict:
    """Round two, versions A and B together: what happened on lines that the past settles, contradicts or never shows."""
    groups: dict[str, dict[str, int]] = {}
    arms = score.runs("sealed")
    for case in score.lines("sealed"):
        tag = case["history_settles_it"]
        # acting pay for three shifts is contradicted by a rule change, the other contradicted rules by wrong past lines
        name = {"yes": "settled", "contradicted": "wrong_past_line"}.get(tag, "never_shown")
        name = "changed_rule" if case["kind"] == "cover_three" else name
        group = groups.setdefault(name, {"lines": 0, "answers": 0})
        group["lines"] += 1
        for run in arms["A"] + arms["B"]:
            result = run["failed"].get(case["line"], ["", score.RIGHT])[1]
            group["answers"] += 1
            group[result] = group.get(result, 0) + 1
    return groups


def build() -> bytes:
    out: dict = {}
    for name, option in SETS.items():
        score = load(option)
        arms = score.runs("sealed")
        cases = score.lines("sealed")
        out[name] = {"lines": len(cases), "past_lines": len(score.lines("history")), "for_a_person": sum(c["total"] is None for c in cases), "arms": {a: [{k: r[k] for k in KEEP} for r in rs] for a, rs in sorted(arms.items())}}
    out["without_policy_by_cause"] = causes(score)
    out["examples"] = [example(score, label, number, why) for label, (number, why) in EXAMPLES.items()]
    return (json.dumps(out, indent=1, ensure_ascii=False) + "\n").encode("utf-8")


def main() -> int:
    check = "--check" in sys.argv
    text = build()
    if check:
        current = TARGET.exists() and TARGET.read_bytes() == text
        print("docs/policy_results.json is up to date" if current else "docs/policy_results.json is out of date: run policy_test/export_results.py")
        return 0 if current else 1
    TARGET.write_bytes(text)
    print("wrote", TARGET.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
