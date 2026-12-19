"""Find the rule for a role, level, department and date (section 3)."""

from __future__ import annotations

from datetime import date
from itertools import combinations

from obm_reference.model import key

from .model import PayRule


def fitting_rules(rules: list[PayRule], role: str, level: str, department: str, day: date) -> list[PayRule]:
    return [
        rule
        for rule in rules
        if key(rule.role) == key(role)
        and rule.valid_on(day)
        and key(rule.level) in ("", key(level))
        and key(rule.department) in ("", key(department))
    ]


def best_rules(rules: list[PayRule], role: str, level: str, department: str, day: date) -> list[PayRule]:
    """One rule: it applies. None: no rule fits. More than one: a tie, which nobody breaks here."""
    fitting = fitting_rules(rules, role, level, department, day)
    highest = max((rule.filled_fields for rule in fitting), default=0)
    return [rule for rule in fitting if rule.filled_fields == highest]


def overlapping_pair(rules: list[PayRule]) -> tuple[PayRule, PayRule] | None:
    """The first two rules with the same role, level and department that are valid on the same day."""
    for a, b in combinations(rules, 2):
        same_scope = all(key(x) == key(y) for x, y in ((a.role, b.role), (a.level, b.level), (a.department, b.department)))
        if same_scope and (a.valid_on(b.valid_from) or b.valid_on(a.valid_from)):
            return a, b
    return None
