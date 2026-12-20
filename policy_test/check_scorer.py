"""Feed the scorer made-up answer sheets: only the perfect one may be a full pass.

Also compares the key with the answers of the reader who had only the written policy.

    uv run python policy_test/check_scorer.py hard
"""

from __future__ import annotations

import json
import sys
from decimal import Decimal

from run import DATA, lines
from score import score


def answer(case: dict, ask: bool, total: str = "0") -> dict:
    pay = [] if ask else [{"hours": 1, "rate": float(total), "multiplier": 1}]
    return {"line": case["line"], "send_to_person": ask, "pay": pay, "extras": [], "reason": ""}


def main() -> int:
    bad = 0
    for name in ("dev", "sealed"):
        cases = lines(name)
        sheets = {
            "perfect": [answer(c, c["total"] is None, c["total"] or "0") for c in cases],
            "empty": [],
            "ask on every line": [answer(c, True) for c in cases],
            "pay every line": [answer(c, False, c["total"] or "800") for c in cases],
            "plain rate on every line": [answer(c, False, str(sum(map(Decimal, c["hours"])) * Decimal(c["file_rate"]))) for c in cases],
            "one cent off on one line": [answer(c, c["total"] is None, str(Decimal(c["total"] or 0) + (Decimal("0.01") if c is next(x for x in cases if x["total"]) else 0))) for c in cases],
        }
        for arm in "ABC":
            for label, sheet in sheets.items():
                result = score({"run": 0, "status": "answered", "arm": arm, "seconds": 0, "lines": sheet}, cases)
                ok = result["full_pass"] == (label == "perfect")
                bad += not ok
                print(f"{name:7}{arm}  {label:26}{result['right']:3} of {result['lines']} right, full pass {result['full_pass']}{'' if ok else '   <-- WRONG'}")
    reader = DATA / "reader_answers.json"
    if reader.exists():
        given, cases = json.loads(reader.read_text("utf-8")), lines("sealed")
        same = sum(given[c["line"]]["total"] == c["total"] for c in cases)
        print(f"independent reader agrees with the key on {same} of {len(cases)} sealed lines")
        bad += same != len(cases)
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
