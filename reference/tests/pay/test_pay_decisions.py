"""A person approves an amount once (section 5)."""

from dataclasses import fields, replace
from decimal import Decimal as D

import pytest
from pay_case import NOW, REVIEWER, approved_file, make_run, person, rule

from pay_reference.model import Refused


def one_cent_off():
    """One open line: P08, calculated 200.00, approved file 199.99."""
    return make_run(approved={"E1": "199.99"})


def approve(run, amount="150.00", reason="agreed", user=REVIEWER, line=0):
    return run.approve(run.lines[line], D(amount), reason, user, NOW)


def test_an_approved_line_pays_the_approved_once_amount():
    run = one_cent_off()
    assert run.status == "Open"
    decision = approve(run)
    (line,) = run.lines
    assert (line.status, line.pays, line.calculated, line.codes) == ("Approved", D("150.00"), D("200.00"), ("P08",))
    assert (decision.amount, decision.reason, decision.user, decision.time) == (D("150.00"), "agreed", REVIEWER, NOW)
    assert run.status == "Calculated"


def test_the_amount_is_rounded_like_any_other():
    assert approve(one_cent_off(), "0.125").amount == D("0.13")


@pytest.mark.parametrize("reason", ["", "   "])
def test_a_reason_is_required(reason):
    with pytest.raises(Refused, match="reason"):
        approve(one_cent_off(), reason=reason)


def test_the_amount_may_be_zero_but_not_negative():
    with pytest.raises(Refused, match="zero or positive"):
        approve(one_cent_off(), "-0.01")
    run = one_cent_off()
    approve(run, "0.00")
    assert (run.lines[0].status, run.lines[0].pays) == ("Approved", 0)


@pytest.mark.parametrize("user", ["creator", "Creator"])
def test_the_creator_of_the_run_cannot_decide(user):
    run = one_cent_off()
    with pytest.raises(Refused, match="created the run"):
        approve(run, user=user)
    assert run.decisions == [] and run.lines[0].status == "Open"


def test_p02_and_p09_cannot_be_approved():
    run = make_run([person(1, "E1"), person(2, "E1")], approved={"E1": "200.00", "E9": "50.00"})
    for line, code in ((0, "P02"), (1, "P02"), (2, "P09")):
        with pytest.raises(Refused, match=code):
            approve(run, line=line)


def test_p02_cannot_be_approved_together_with_another_code():
    run = make_run([person(1, "E1"), person(2, "E1")], approved={"E1": "199.99"})
    assert run.lines[0].code_text == "P02;P08"
    with pytest.raises(Refused, match="P02"):
        approve(run)


def test_only_an_open_line_can_be_approved():
    with pytest.raises(Refused, match="not open"):
        approve(make_run())  # nothing is wrong with it
    run = one_cent_off()
    approve(run)
    with pytest.raises(Refused, match="not open"):
        approve(run)  # already approved


# --- lapse ---


def recalculated_after(change):
    run = one_cent_off()
    decision = approve(run)
    change(run.data)
    run.calculate()
    return run, decision


def test_a_decision_survives_a_calculation_with_the_same_result():
    run, decision = recalculated_after(lambda data: data.employees.append(person(2, "E2")))
    assert not decision.lapsed
    assert [line.status for line in run.lines] == ["Approved", "Open"]


def different_fields(decision, line):
    return [f.name for f in fields(line.case) if getattr(decision.seen, f.name) != getattr(line.case, f.name)]


@pytest.mark.parametrize(
    "field, rules, approved_amount, expected",
    [
        # (codes, calculated, approved) after the change; before it was P08, 200.00 and 199.99.
        ("codes", [rule("OLD", end="2027-01-08"), rule("NEW", start="2027-01-09")], "199.99", (("P05", "P08"), "200.00", "199.99")),
        ("calculated", [rule("R1", "20.01")], "199.99", (("P08",), "200.10", "199.99")),
        ("approved", [rule("R1")], "199.98", (("P08",), "200.00", "199.98")),
    ],
)
def test_it_lapses_when_a_result_changes(field, rules, approved_amount, expected):
    def change(data):
        data.rules = rules
        data.approved.update(approved_file({"E1": approved_amount}))

    run, decision = recalculated_after(change)
    (line,) = run.lines
    assert (line.codes, str(line.calculated), str(line.approved)) == expected
    assert different_fields(decision, line) == [field]
    assert decision.lapsed and (line.status, line.pays, run.status) == ("Open", None, "Open")


@pytest.mark.parametrize(
    "field, value",
    [("employee", "E2"), ("raw_title", "Sr. Whse Lead"), ("level", "SR"), ("department", "SALES"), ("hours", D("5"))],
)
def test_it_lapses_when_the_employee_row_changes_even_without_a_calculated_amount(field, value):
    """No rule fits before or after, and E1 and E2 both have 200.00 in the approved file, so the
    codes and amounts stay the same. Only the changed field shows that this is another case."""
    run = make_run(rules=[], approved={"E1": "200.00", "E2": "200.00"})
    decision = approve(run, "200.00")
    assert run.lines[0].pays == D("200.00")
    run.data.employees[0] = replace(run.data.employees[0], **{field: value})
    line = run.calculate()[0]
    assert (line.codes, line.calculated, line.approved) == (("P03",), None, D("200.00"))
    assert different_fields(decision, line) == [field]
    assert decision.lapsed and (line.status, line.pays) == ("Open", None)


def test_the_same_codes_and_title_typed_differently_are_the_same_case():
    run = make_run([person(level="SR")], rules=[])
    decision = approve(run)
    run.data.employees[0] = person(employee="e1", title=" CLERK ", level="sr", department="Ops", hours="10.00")
    run.calculate()
    assert not decision.lapsed and run.lines[0].status == "Approved"


def test_a_lapsed_decision_is_kept_and_does_not_come_back():
    run, decision = recalculated_after(lambda data: data.approved.update(approved_file({"E1": "199.98"})))
    run.data.approved.update(approved_file({"E1": "199.99"}))  # the case the person saw
    run.calculate()
    assert run.lines[0].status == "Open" and run.decisions == [decision]
    second = approve(run, "160.00")
    assert run.lines[0].pays == D("160.00") and run.decisions == [decision, second]


def test_fixing_the_source_closes_the_line_without_a_decision():
    run, decision = recalculated_after(lambda data: data.approved.update(approved_file({"E1": "200.00"})))
    assert decision.lapsed
    assert (run.lines[0].status, run.lines[0].pays) == ("Calculated", D("200.00"))


def test_a_decision_on_a_screen_that_is_out_of_date_does_not_count():
    run = one_cent_off()
    seen = run.lines[0]
    run.data.employees[0] = replace(run.data.employees[0], hours=D("11"))
    run.calculate()
    decision = run.approve(seen, D("200.00"), "agreed", REVIEWER, NOW)
    assert decision.lapsed and run.lines[0].status == "Open"


def test_a_decision_on_a_line_that_was_fixed_meanwhile_lapses_too():
    run = one_cent_off()
    seen = run.lines[0]
    run.data.approved.update(approved_file({"E1": "200.00"}))
    run.calculate()
    assert run.approve(seen, D("150.00"), "agreed", REVIEWER, NOW).lapsed
    assert (run.lines[0].status, run.lines[0].pays) == ("Calculated", D("200.00"))
