"""Pick and roughen the job titles for the suggestion test.

Titles and right answers come from Statistics Canada's National Occupational
Classification (NOC 2021 V1.0, Elements file). A fixed seed does all the choosing.

    uv run python ai_test/build_cases.py <noc-2021-v1.0-elements.csv>
"""

from __future__ import annotations

import csv
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "titles"
SEED = 2027

ROLES = {
    "ACCT-CLERK": "14200", "ACCOUNTANT": "11100", "BOOKKEEPER": "12200", "FIN-MGR": "10010",
    "HR-OFFICER": "12101", "BUYER": "12102", "ADMIN-ASST": "13110", "OFFICE-CLERK": "14100",
    "LOGISTICS": "13201", "SC-SUPV": "12013", "SHIPPER": "14400", "STOREKEEPER": "14401",
    "INVENTORY": "14403", "HANDLER": "75101", "DRIVER": "73300", "SALES-REP": "64101",
    "SALES-MGR": "60010", "IT-SUPPORT": "22221",
}
ABBREVIATIONS = {
    "accounting": "acctg", "accounts": "accts", "account": "acct", "administrative": "admin",
    "administrator": "admin", "agent": "agt", "analyst": "anlst", "assistant": "asst",
    "associate": "assoc", "clerk": "clk", "commercial": "comm", "computer": "comp",
    "control": "ctrl", "controller": "ctrlr", "coordinator": "coord", "customer": "cust",
    "department": "dept", "director": "dir", "distribution": "dist", "driver": "drvr",
    "equipment": "equip", "financial": "fin", "freight": "frt", "general": "gen",
    "inventory": "inv", "management": "mgmt", "manager": "mgr", "manufacturing": "mfg",
    "materials": "matls", "material": "matl", "office": "ofc", "officer": "ofcr",
    "operations": "ops", "operator": "oper", "payable": "pay", "personnel": "pers",
    "production": "prod", "purchasing": "purch", "receivable": "rec", "receiving": "recv",
    "representative": "rep", "sales": "sls", "secretary": "secy", "service": "svc",
    "shipping": "shpg", "specialist": "spec", "supervisor": "supv", "support": "supp",
    "system": "sys", "systems": "sys", "technical": "tech", "technician": "tech",
    "transport": "trans", "transportation": "trans", "truck": "trk", "warehouse": "whse",
    "wholesale": "whsl",
}
# cases per set: titles per role, outside titles from nearby groups, outside titles from anywhere, generic words
SIZES = {"dev": (1, 3, 3, 4), "test": (6, 12, 12, 12)}


def read_noc(path: str) -> dict[str, dict]:
    groups: dict[str, dict] = defaultdict(lambda: {"name": "", "known": [], "all": []})
    with open(path, encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            group = groups[row["Code - NOC 2021 V1.0"]]
            group["name"] = row["Class title"].strip()
            kind, title = row["Element Type Label English"], row["Element Description English"].strip()
            if kind.startswith("Illustrative"):
                group["known"].append(title)
            elif kind == "All examples" and "Armed Forces" not in title:
                group["all"].append(title)
    return groups


def roughen(title: str, rng: random.Random) -> str:
    """Write a clean title the way an old HR system might hold it."""
    words = [ABBREVIATIONS[w] if w in ABBREVIATIONS and rng.random() < 0.7 else w for w in title.split()]
    text = " ".join(words).replace(" - ", rng.choice([" - ", "-", "/", ", "]))
    style = rng.random()
    if style < 0.35:
        text = text.upper()
    elif style < 0.85:
        text = re.sub(r"[A-Za-z][A-Za-z']*", lambda m: m[0][0].upper() + m[0][1:], text)
    extra = rng.random()
    if extra < 0.2:
        text = rng.choice(["Sr. ", "Sr ", "Jr. "]) + text
    elif extra < 0.4:
        text += rng.choice([" I", " II", " III", " (FT)", " (PT)"])
    return text


def generic_words(groups: dict[str, dict]) -> list[str]:
    """Last words shared by titles of three or more roles, which alone say nothing."""
    owners = defaultdict(set)
    for role, code in ROLES.items():
        for title in groups[code]["all"]:
            owners[title.split(" - ")[0].split()[-1].lower()].add(role)
    titles = {t.lower() for g in groups.values() for t in g["all"] + g["known"]}
    return sorted(w for w, roles in owners.items() if len(roles) >= 3 and w not in titles)


def choose(groups: dict[str, dict]) -> dict[str, list[dict]]:
    rng = random.Random(SEED)
    owners = defaultdict(set)
    for code, group in groups.items():
        for title in group["all"] + group["known"]:
            owners[title.lower()].add(code)

    def usable(code: str) -> list[str]:
        known = {t.lower() for t in groups[code]["known"]}
        titles = sorted({t for t in groups[code]["all"] if t.lower() not in known and len(owners[t.lower()]) == 1})
        rng.shuffle(titles)
        return titles

    inside = {role: usable(code) for role, code in ROLES.items()}
    outside = sorted(set(groups) - set(ROLES.values()))
    nearby = [c for c in outside if any(c[:2] == code[:2] for code in ROLES.values())]
    far = [c for c in outside if c not in nearby]
    rng.shuffle(nearby)
    rng.shuffle(far)
    words = generic_words(groups)
    rng.shuffle(words)

    sets = {}
    for name, (per_role, near_count, far_count, word_count) in SIZES.items():
        rows = []
        for role, titles in inside.items():
            for title in titles[:per_role]:
                rows.append(("role", title, ROLES[role], role))
            del titles[:per_role]
        for kind, codes, count in (("nearby occupation", nearby, near_count), ("other occupation", far, far_count)):
            picked = 0
            while picked < count and codes:
                code = codes.pop()
                if titles := usable(code):
                    rows.append((kind, titles[0], code, ""))
                    picked += 1
        rows += [("generic word", words.pop(), "", "") for _ in range(min(word_count, len(words)))]
        rng.shuffle(rows)
        sets[name] = [
            {"case": f"{name[0].upper()}{i:03d}", "raw_title": roughen(title, rng), "right_role": role,
             "kind": kind, "noc_title": title, "noc_group": code}
            for i, (kind, title, code, role) in enumerate(rows, 1)
        ]
    return sets


def write(path: Path, rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    groups = read_noc(sys.argv[1])
    OUT.mkdir(parents=True, exist_ok=True)
    write(OUT / "roles.csv", [
        {"role": role, "noc_group": code, "name": groups[code]["name"], "known_titles": "; ".join(groups[code]["known"])}
        for role, code in ROLES.items()])
    for name, rows in choose(groups).items():
        write(OUT / f"{name}.csv", rows)
        counts = {k: sum(r["kind"] == k for r in rows) for k in dict.fromkeys(r["kind"] for r in rows)}
        print(name, len(rows), counts)
    return 0


if __name__ == "__main__":
    sys.exit(main())
