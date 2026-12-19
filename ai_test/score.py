"""Score every method on the test set and write docs/ai_results.json.

    uv run python ai_test/score.py          score the test set
    uv run python ai_test/score.py dev      show the development set, case by case
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from methods import TextMatch, exact_match, read, tune_thresholds

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "titles" / "runs"


def count(cases: list[dict], answers: dict[str, str]) -> dict[str, int]:
    result = {"right_role": 0, "rightly_silent": 0, "silent_but_role_exists": 0, "wrong_role": 0}
    for case in cases:
        given, right = answers[case["case"]], case["right_role"]
        if given:
            result["right_role" if given == right else "wrong_role"] += 1
        else:
            result["silent_but_role_exists" if right else "rightly_silent"] += 1
    result["research_needed"] = len(cases) - result["right_role"]
    return result


def runs(name: str) -> list[dict]:
    return [json.loads(p.read_text("utf-8")) for p in sorted(RUNS.glob(f"{name}-*.json"))]


def main() -> int:
    name = "dev" if "dev" in sys.argv else "test"
    cases = read(f"{name}.csv")
    matcher = TextMatch()
    thresholds = tune_thresholds(matcher)
    answers = {
        "exact match": {c["case"]: exact_match(c["raw_title"]) for c in cases},
    }
    for setting, threshold in thresholds.items():
        answers[f"text, {setting}"] = {c["case"]: matcher.suggest(c["raw_title"], threshold) for c in cases}
    recorded = runs(name)
    for run in recorded:
        answers[f"AI run {run['run']}"] = {case: s["role"] for case, s in run["suggestions"].items()}
    results = {method: count(cases, given) for method, given in answers.items()}

    print(f"{len(cases)} titles, text thresholds {thresholds}")
    print(f"{'':16}{'right':>7}{'silent ok':>11}{'silent':>8}{'wrong':>7}{'research':>10}")
    for method, r in results.items():
        print(f"{method:16}{r['right_role']:7}{r['rightly_silent']:11}{r['silent_but_role_exists']:8}"
              f"{r['wrong_role']:7}{r['research_needed']:10}")
    if name == "dev":
        for c in cases:
            print(c["case"], c["raw_title"], "|", c["right_role"] or "-", "|", *(a[c["case"]] or "-" for a in answers.values()))
        return 0

    report = {
        "how_to_reproduce": "uv run python ai_test/score.py",
        "titles": len(cases),
        "with_a_right_role": sum(bool(c["right_role"]) for c in cases),
        "text_matching_thresholds": thresholds,
        "results": results,
        "ai": [{k: run[k] for k in ("run", "model_requested", "models_used", "effort", "seconds", "list_price_usd")}
               for run in recorded],
    }
    (ROOT / "docs" / "ai_results.json").write_bytes((json.dumps(report, indent=2) + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
