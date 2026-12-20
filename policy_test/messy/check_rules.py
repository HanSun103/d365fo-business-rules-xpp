"""Break one pay rule at a time and show which sealed lines notice.

A rule that no line notices is not tested. Also prints wording that the policy shares with the notes.

    uv run python policy_test/messy/check_rules.py
"""

from __future__ import annotations

import inspect
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.argv = [sys.argv[0], tempfile.mkdtemp()]

import json  # noqa: E402

import cases2 as c  # noqa: E402

BROKEN = {
    "level ignored": ("base + LEVEL[f.level]", "base"),
    "level paid on acting": ("acting[d] = max(own, rate)", "acting[d] = max(own, rate + LEVEL[f.level])"),
    "limit taken from rate with level": ("base * D(\"1.15\")", "own * D(\"1.15\")"),
    "no 15% limit": ("min(rate, cents(base * D(\"1.15\")))", "rate"),
    "acting may lower the pay": ("max(own, rate)", "rate"),
    "old rule: five shifts": ("(3, D(\"1.75\"), D(4))", "(5, D(\"1.75\"), D(4))"),
    "acting from two shifts": ("(3, D(\"1.75\"), D(4))", "(2, D(\"1.75\"), D(4))"),
    "last week forgotten": ("[], f.covered_before", "[], 0"),
    "own shift does not break the row": ("        row, before = [], 0\n", "        row, before = row, 0\n"),
    "old night premium": ("(3, D(\"1.75\"), D(4))", "(3, D(\"1.50\"), D(4))"),
    "old call-in minimum": ("(3, D(\"1.75\"), D(4))", "(3, D(\"1.75\"), D(3))"),
    "no call-in minimum": ("max(call_in - f.hours[day], D(0))", "D(0)"),
    "top-up at overtime rate": ("D(0)), own)", "D(0)), own * D(\"1.5\"))"),
    "two premiums on one hour": ("sorted(premiums, key=lambda p: -p[1])[:1]", "premiums"),
    "Sunday premium on a call-in": (" and 6 not in f.call_in_days", ""),
    "premium multiplied by overtime": ("            add(code, hours, amount)\n", "            add(code, hours + extra / 2, amount)\n"),
    "overtime at the own rate": ("rate * D(\"1.5\")", "own * D(\"1.5\")"),
    "old rate always kept": ("if not f.wanted_move or mistake", "if True or mistake"),
    "old rate never kept": ("if not f.wanted_move or mistake", "if False or mistake"),
    "rate of the end of the week": ("role_rate(f.role, f.monday)", "role_rate(f.role, f.monday + timedelta(days=6))"),
    "fixed amounts forgotten": ("in f.extras:", "in []:"),
}


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def main() -> int:
    facts, original = {}, c.make

    def remember(*args):
        result = original(*args)
        remember.last = result[0]
        return result

    real_line = c.line

    def line(*args, **options):
        row = real_line(*args, **options)
        facts[id(row)] = (row, remember.last)
        return row

    c.make, c.line = remember, line
    c.main()
    sealed = [(row, f) for row, f in facts.values() if row.get("line", "").startswith("U") and not f.refer]
    source, missed = inspect.getsource(c.register), []
    for name, (old, new) in BROKEN.items():
        assert source.count(old) == 1, name
        space = dict(vars(c))
        exec("from __future__ import annotations\n" + source.replace(old, new), space)
        hit = [row["line"] for row, f in sealed if c.cents(sum((q * r for _, q, r in space["register"](f)), c.D(0))) != c.D(row["total"])]
        print(f"{name:36} {len(hit):2}  {' '.join(hit[:8])}")
        missed += [] if hit else [name]
    root = Path(__file__).resolve().parents[2]
    policy = words((root / "policy_test/skill/northlake-hourly-pay/SKILL.md").read_text("utf-8").split("---\n", 2)[2])
    known = {tuple(policy[i:i + 5]) for i in range(len(policy))}
    for x in json.loads((root / "data/policy_hard/sealed.json").read_text("utf-8")):
        note = words(x["note"])
        shared = [" ".join(note[i:i + 5]) for i in range(len(note) - 4) if tuple(note[i:i + 5]) in known]
        if shared:
            print("shared wording", x["line"], shared)
    print("not tested:", missed or "none")
    return bool(missed)


if __name__ == "__main__":
    sys.exit(main())
