"""The plain-language trace of a line."""

from decimal import Decimal as D

from pay_case import NOW, REVIEWER, make_run, person, rule

from pay_reference.trace import explain


def trace(run, line=0):
    return dict(explain(run.lines[line], run.data))


def test_a_general_rule():
    assert trace(make_run([person(title="CLERK")])) == {
        "Title": "'CLERK' means role CLERK.",
        "Rule": "R1 (general) applies. No other rule fits.",
        "Amount": "10 hours x 20.00 = 200.00.",
        "Approved file": "Matches the approved amount of 200.00.",
    }


def test_a_more_specific_rule_says_what_it_beat():
    rules = [rule("R1"), rule("R2", "22.45", level="SR", department="OPS")]
    steps = trace(make_run([person(level="SR", hours="37.5")], rules, {"E1": "800.00"}))
    assert steps["Rule"] == "R2 (level SR and department OPS) applies. It is more specific than R1 (general)."
    assert steps["Amount"] == "37.5 hours x 22.45 = 841.875, rounded to 841.88."
    assert steps["Approved file"] == "The approved amount is 800.00, 41.88 less."


def test_a_tie_and_a_missing_rule():
    rules = [rule("R2", level="SR"), rule("R3", department="OPS")]
    steps = trace(make_run([person(level="SR")], rules))
    assert steps["Rule"] == "R2 (level SR) and R3 (department OPS) fit equally well. The rules do not say which one counts."
    assert steps["Amount"] == "Not calculated: no single rule applies."
    assert trace(make_run(rules=[]))["Rule"] == "No rule fits CLERK, no level, department OPS on 2027-01-15."


def test_a_rate_change_inside_the_period():
    rules = [rule("OLD", "19.00", end="2027-01-08"), rule("NEW", start="2027-01-09")]
    assert trace(make_run(rules=rules))["Rate change"] == (
        "On 2027-01-01 it was OLD (general) at 19.00. The rule on 2027-01-15 is used: NEW at 20.00."
    )


def test_unknown_title_repeated_employee_and_unclaimed_amount():
    run = make_run([person(1, "E1", title="Clk II"), person(2, "E1", title="")], approved={"E9": "1234.50"})
    assert trace(run) == {
        "Title": "'Clk II' is not in the title map.",
        "Employee": "E1 appears more than once in the run.",
        "Amount": "Not calculated: the role is unknown.",
        "Approved file": "There is no approved amount for this employee.",
    }
    assert trace(run, 1)["Title"] == "The title is blank."
    assert trace(run, 2) == {"Approved file": "E9 has an approved amount of 1,234.50 but is not in the run."}


def test_a_decision_is_part_of_the_trace():
    run = make_run([person(hours="0")])
    run.approve(run.lines[0], D("150.00"), "agreed with HR", REVIEWER, NOW)
    steps = trace(run)
    assert steps["Amount"] == "Not calculated: hours are 0."
    assert steps["Decision"] == "reviewer approved 150.00 once: agreed with HR"
