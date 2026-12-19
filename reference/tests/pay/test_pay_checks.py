"""Line checks and amounts (section 4)."""

from decimal import Decimal as D

import pytest
from pay_case import codes, make_run, only_line, person, rule


def test_a_clear_line_is_calculated():
    line = only_line()
    assert (line.role, line.rule.rule, line.calculated, line.approved) == ("CLERK", "R1", D("200.00"), D("200.00"))
    assert (line.status, line.codes, line.pays) == ("Calculated", (), D("200.00"))


# --- amounts ---


@pytest.mark.parametrize(
    "hours, rate, amount",
    [
        ("37.5", "22.45", "841.88"),  # 841.875; half down would give .87
        ("0.25", "20.10", "5.03"),  # 5.025; half to even would give 5.02
        ("82.50", "43.21", "3564.83"),  # 3,564.825
        ("0.01", "20.40", "0.20"),  # 0.204
    ],
)
def test_pay_is_rounded_half_away_from_zero(hours, rate, amount):
    line = only_line(people=[person(hours=hours)], rules=[rule("R1", rate)], approved={"E1": amount})
    assert (str(line.calculated), line.codes) == (amount, ())


# --- P01 ---


@pytest.mark.parametrize("typed", ["SR. WHSE LEAD", "  sr.  Whse   Lead ", "Sr.\tWhse Lead"])
def test_titles_ignore_case_and_extra_spaces(typed):
    line = only_line(people=[person(title=typed)], rules=[rule("R1", role="LEAD-HAND")])
    assert (line.role, line.status) == ("LEAD-HAND", "Calculated")


@pytest.mark.parametrize("typed", ["Sr Whse Lead", "Sr.WhseLead", "", "   "])
def test_p01_unknown_or_blank_title(typed):
    line = only_line(people=[person(title=typed)])
    assert (line.code_text, line.role, line.rule, line.calculated, line.pays) == ("P01", "", None, None, None)
    assert line.status == "Open"


# --- P02 ---


def test_p02_is_on_every_copy_in_any_case():
    run = make_run([person(1, "E1"), person(2, "E2"), person(3, "e1"), person(4, "E1")], approved={"E1": "200.00", "E2": "200.00"})
    assert codes(run) == {1: "P02", 2: "", 3: "P02", 4: "P02"}


# --- P03 and P04 ---


def test_p03_no_rule_on_the_period_end():
    line = only_line(rules=[rule("R1", end="2027-01-14")])
    assert (line.code_text, line.rule, line.calculated) == ("P03", None, None)


def test_a_rule_that_ends_on_the_period_end_still_applies():
    assert only_line(rules=[rule("R1", end="2027-01-15")]).status == "Calculated"


def test_p04_a_tie_is_not_calculated_even_at_the_same_rate():
    rules = [rule("R1"), rule("R2", "20.00", level="SR"), rule("R3", "20.00", department="OPS")]
    line = only_line(people=[person(level="SR")], rules=rules)
    assert (line.code_text, line.rule, line.calculated) == ("P04", None, None)


# --- P05 ---


def test_p05_rate_change_inside_the_period_uses_the_rule_at_the_end():
    rules = [rule("OLD", "19.00", end="2027-01-08"), rule("NEW", "20.00", start="2027-01-09")]
    line = only_line(rules=rules)
    assert (line.code_text, line.rule.rule, line.calculated, line.status) == ("P05", "NEW", D("200.00"), "Open")


def test_p05_another_rule_counts_even_at_the_same_rate():
    assert only_line(rules=[rule("OLD", end="2027-01-08"), rule("NEW", start="2027-01-09")]).code_text == "P05"


@pytest.mark.parametrize("change, code", [("2027-01-01", ""), ("2027-01-02", "P05"), ("2027-01-15", "P05"), ("2027-01-16", "")])
def test_p05_only_for_a_change_after_the_first_day_and_up_to_the_last(change, code):
    rules = [rule("R1"), rule("OPS", "20.00", department="OPS", start=change)]
    assert only_line(rules=rules).code_text == code


def test_p05_when_there_was_no_rule_at_the_start():
    assert only_line(rules=[rule("R1", start="2027-01-04")]).code_text == "P05"


def test_p05_when_the_start_was_a_tie_that_includes_the_same_rule():
    rules = [rule("OPS", department="OPS"), rule("SR", level="SR", end="2027-01-08")]
    assert only_line(people=[person(level="SR")], rules=rules).code_text == "P05"


def test_p05_needs_one_best_rule_at_the_end():
    assert only_line(rules=[rule("R1", end="2027-01-08")]).code_text == "P03"
    tie_at_end = [rule("OPS", department="OPS"), rule("SR", level="SR", start="2027-01-09")]
    assert only_line(people=[person(level="SR")], rules=tie_at_end).code_text == "P04"


# --- P06 to P08 ---


@pytest.mark.parametrize("hours", ["0", "-0.25"])
def test_p06_hours_must_be_positive(hours):
    line = only_line(people=[person(hours=hours)])
    assert (line.code_text, line.calculated, line.rule) == ("P06", None, None)


def test_p07_no_approved_amount_still_shows_the_calculated_one():
    line = only_line(approved={})
    assert (line.code_text, line.calculated, line.approved) == ("P07", D("200.00"), None)


def test_an_approved_amount_of_zero_is_an_approved_amount():
    assert only_line(approved={"E1": "0.00"}).code_text == "P08"


def test_the_approved_file_is_matched_without_case():
    assert only_line(approved={"e1": "200.00"}).status == "Calculated"


@pytest.mark.parametrize("amount, code", [("199.99", "P08"), ("200.00", ""), ("200.01", "P08")])
def test_p08_one_cent_is_a_difference(amount, code):
    assert only_line(approved={"E1": amount}).code_text == code


# --- P09, order and combinations ---


def test_p09_lines_come_last_ordered_by_employee():
    run = make_run([person(2, "E5"), person(1, "E7")], approved={"E9": "10.00", "E5": "200.00", "e3": "30.00", "E7": "200.00"})
    assert [(l.line_number, l.employee, l.code_text) for l in run.lines] == [
        (1, "E7", ""), (2, "E5", ""), (None, "e3", "P09"), (None, "E9", "P09"),
    ]
    line = run.lines[-1]
    assert (line.approved, line.status) == (D("10.00"), "Open")
    assert (line.raw_title, line.role, line.department, line.hours, line.calculated) == ("", "", "", None, None)


def test_every_code_that_applies_is_reported_in_order():
    run = make_run([person(1, "E1", title="?", hours="0"), person(2, "E1", title="?", hours="0")], approved={})
    assert codes(run) == {1: "P01;P02;P06;P07", 2: "P01;P02;P06;P07"}
    rules = [rule("OLD", "19.00", end="2027-01-08"), rule("NEW", "21.00", start="2027-01-09")]
    assert only_line(rules=rules).code_text == "P05;P08"
    assert only_line(rules=rules, people=[person(hours="0")]).code_text == "P05;P06"
    assert only_line(rules=[], people=[person(hours="0")], approved={}).code_text == "P03;P06;P07"
