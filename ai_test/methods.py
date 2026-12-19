"""The two methods without AI: exact match and text matching."""

from __future__ import annotations

import csv
import math
import re
from collections import Counter
from pathlib import Path

from build_cases import ABBREVIATIONS

TITLES = Path(__file__).resolve().parents[1] / "data" / "titles"
EXPANSIONS = {short: full for full, short in ABBREVIATIONS.items()}
NOISE = {"sr", "jr", "i", "ii", "iii", "ft", "pt"}


def read(name: str) -> list[dict[str, str]]:
    with open(TITLES / name, encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def known_titles() -> list[tuple[str, str]]:
    """(title, role) for every title the company already knows, role names included."""
    return [(title, r["role"]) for r in read("roles.csv") for title in [r["name"], *r["known_titles"].split("; ")]]


def normal(title: str) -> str:
    """Lower case, abbreviations written out, levels and tags removed."""
    words = re.findall(r"[a-z0-9']+", title.lower())
    return " ".join(EXPANSIONS.get(w, w) for w in words if w not in NOISE)


def exact_match(title: str) -> str:
    wanted = " ".join(title.lower().split())
    return next((role for known, role in known_titles() if known.lower() == wanted), "")


class TextMatch:
    """Nearest known title by shared three-letter pieces, rare pieces counting more."""

    def __init__(self) -> None:
        known = [(normal(title), role) for title, role in known_titles()]
        seen = Counter(piece for title, _ in known for piece in set(self._pieces(title)))
        self._weight = {piece: math.log(1 + len(known) / count) for piece, count in seen.items()}
        self._default = math.log(1 + len(known))
        self._known = [(self._vector(title), role) for title, role in known]

    @staticmethod
    def _pieces(text: str) -> list[str]:
        padded = f"  {text} "
        return [padded[i:i + 3] for i in range(len(padded) - 2)]

    def _vector(self, text: str) -> dict[str, float]:
        vector = {p: n * self._weight.get(p, self._default) for p, n in Counter(self._pieces(text)).items()}
        length = math.sqrt(sum(v * v for v in vector.values()))
        return {p: v / length for p, v in vector.items()}

    def best(self, title: str) -> tuple[str, float]:
        vector = self._vector(normal(title))
        scores = [(sum(v * known.get(p, 0.0) for p, v in vector.items()), role) for known, role in self._known]
        score, role = max(scores)
        return role, score

    def suggest(self, title: str, threshold: float) -> str:
        role, score = self.best(title)
        return role if score >= threshold else ""


def tune_thresholds(matcher: TextMatch) -> dict[str, float]:
    """Two thresholds from the development set.

    best: the most right answers, silence included. cautious: the lowest one without a
    wrong suggestion. The lowest threshold wins a tie.
    """
    cases = read("dev.csv")
    steps = [i / 100 for i in range(0, 101, 5)]

    def right(threshold: float) -> int:
        return sum(matcher.suggest(c["raw_title"], threshold) == c["right_role"] for c in cases)

    def wrong(threshold: float) -> int:
        return sum(matcher.suggest(c["raw_title"], threshold) not in ("", c["right_role"]) for c in cases)

    return {"best": max(steps, key=lambda t: (right(t), -t)), "cautious": min(t for t in steps if not wrong(t))}
