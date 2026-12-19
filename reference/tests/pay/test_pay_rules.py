"""Finding the rule (section 3)."""

from datetime import date

import pytest
from pay_case import END, rule

from pay_reference.rules import best_rules, overlapping_pair

GENERAL = rule("GENERAL", "20.00")
SENIOR = rule("SENIOR", "25.00", level="SR")
SALES = rule("SALES", "22.00", department="SALES")
SENIOR_SALES = rule("SENIOR-SALES", "27.00", level="SR", department="SALES")


def best(rules, level="", department="OPS", day=END, role="CLERK"):
    return [r.rule for r in best_rules(rules, role, level, department, day)]


@pytest.mark.parametrize(
    "level, department, expected",
    [
        ("", "OPS", ["GENERAL"]),
        ("JR", "OPS", ["GENERAL"]),
        ("SR", "OPS", ["SENIOR"]),
        ("", "SALES", ["SALES"]),
        ("SR", "SALES", ["SENIOR-SALES"]),
    ],
)
def test_the_rule_with_most_filled_fields_applies(level, department, expected):
    assert best([GENERAL, SENIOR, SALES, SENIOR_SALES], level, department) == expected


def test_a_level_rule_and_a_department_rule_tie():
    assert best([GENERAL, SENIOR, SALES], "SR", "SALES") == ["SENIOR", "SALES"]


def test_they_tie_even_at_the_same_rate():
    assert best([GENERAL, SENIOR, rule("SALES", "25.00", department="SALES")], "SR", "SALES") == ["SENIOR", "SALES"]


def test_no_rule_fits_another_role_or_another_level():
    assert best([GENERAL], role="BUYER") == []
    assert best([SENIOR], "LEAD") == []


def test_a_blank_level_or_department_only_gets_rules_that_leave_it_blank():
    assert best([SENIOR, SALES], "", "") == []
    assert best([GENERAL, SENIOR, SALES], "", "") == ["GENERAL"]


def test_codes_are_compared_without_case():
    assert best([GENERAL, SENIOR_SALES], "sr", "Sales", role="clerk") == ["SENIOR-SALES"]


@pytest.mark.parametrize(
    "day, expected",
    [(date(2027, 1, 9), []), (date(2027, 1, 10), ["R"]), (date(2027, 1, 20), ["R"]), (date(2027, 1, 21), [])],
)
def test_valid_from_and_valid_to_are_both_inclusive(day, expected):
    assert best([rule("R", start="2027-01-10", end="2027-01-20")], day=day) == expected


def test_a_blank_valid_to_never_ends():
    assert best([GENERAL], day=date(2099, 12, 31)) == ["GENERAL"]


# --- overlapping dates ---


def overlap(a, b):
    """The order of the two rules must not matter."""
    found = overlapping_pair([a, b]) is not None
    assert found == (overlapping_pair([b, a]) is not None)
    return found


def test_rules_that_share_one_day_overlap():
    first = rule("A", end="2027-01-10")
    assert overlap(first, rule("B", start="2027-01-10"))
    assert not overlap(first, rule("B", start="2027-01-11"))


def test_a_rule_inside_the_dates_of_another_overlaps():
    assert overlap(rule("A"), rule("B", start="2026-06-01", end="2026-06-30"))


def test_only_the_same_role_level_and_department_can_overlap():
    assert not overlap(GENERAL, SENIOR)
    assert not overlap(SENIOR, rule("B", level="LEAD"))
    assert not overlap(SALES, rule("B", department="OPS"))
    assert not overlap(GENERAL, rule("B", role="BUYER"))
    assert overlap(SENIOR_SALES, rule("B", level="sr", department="sales", role="clerk"))
