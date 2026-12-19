"""Ask a language model for a role per raw title and record the answers.

Only job titles are sent. The run goes through the Claude Code command line, so
it needs a signed-in `claude`. The recorded answers are committed, so scoring
needs no AI access.

    uv run python ai_test/suggest.py dev          try the prompt
    uv run python ai_test/suggest.py test 1       scored run number 1
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from methods import read

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "titles" / "runs"
MODEL = "claude-opus-5-5"
EFFORT = "low"
BATCH = 30

INSTRUCTIONS = """You help an HR team match job titles from an old system to the company's standard roles.

For each title, give the one standard role whose occupation it belongs to, or null.
Give null when the title is too general to point to one role, or when it belongs to an
occupation the company does not have, even if a role sounds similar. A person checks every
suggestion and a wrong one can change someone's pay, so null is better than a guess.

Titles may be abbreviated. Ignore level and employment tags such as Sr, II or (PT).
Give a reason of at most 12 words that helps the person check."""

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["suggestions"],
    "properties": {"suggestions": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["case", "role", "reason"],
        "properties": {"case": {"type": "string"}, "role": {"type": ["string", "null"]}, "reason": {"type": "string"}},
    }}},
}


def role_list() -> str:
    return "\n".join(f"{r['role']}: {r['name']}. Examples: {r['known_titles']}" for r in read("roles.csv"))


def ask(cases: list[dict]) -> dict:
    prompt = ("Standard roles:\n" + role_list() + "\n\nTitles:\n"
              + "\n".join(f"{c['case']}: {c['raw_title']}" for c in cases))
    command = [shutil.which("claude"), "-p", "--model", MODEL, "--effort", EFFORT, "--safe-mode", "--tools", "",
               "--no-session-persistence", "--output-format", "json",
               "--system-prompt", INSTRUCTIONS, "--json-schema", json.dumps(SCHEMA)]
    with tempfile.TemporaryDirectory() as empty_folder:
        done = subprocess.run(command, input=prompt, capture_output=True, text=True, encoding="utf-8", cwd=empty_folder)
    if done.returncode:
        raise SystemExit(done.stderr or done.stdout)
    return json.loads(done.stdout)


def main() -> int:
    name, number = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "0"
    cases = read(f"{name}.csv")
    roles = {r["role"] for r in read("roles.csv")}
    suggestions, cost, models, start = {}, 0.0, set(), time.time()
    for first in range(0, len(cases), BATCH):
        batch = cases[first:first + BATCH]
        reply = ask(batch)
        answers = {s["case"]: s for s in reply["structured_output"]["suggestions"]}
        if set(answers) != {c["case"] for c in batch}:
            raise SystemExit("the reply does not cover the batch exactly")
        for case, answer in answers.items():
            if answer["role"] is not None and answer["role"] not in roles:
                raise SystemExit(f"{case}: unknown role {answer['role']}")
            suggestions[case] = {"role": answer["role"] or "", "reason": answer["reason"]}
        cost += reply["total_cost_usd"]
        models |= set(reply["modelUsage"])
    RUNS.mkdir(parents=True, exist_ok=True)
    record = {"set": name, "run": number, "model_requested": MODEL, "models_used": sorted(models), "effort": EFFORT,
              "titles": len(cases), "seconds": round(time.time() - start, 1), "list_price_usd": round(cost, 4),
              "suggestions": suggestions}
    path = RUNS / f"{name}-{number}.json"
    path.write_bytes((json.dumps(record, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
    print(path.name, len(suggestions), "titles", record["seconds"], "s", record["list_price_usd"], "USD", record["models_used"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
