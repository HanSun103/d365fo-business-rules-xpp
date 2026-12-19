"""Suggestions for unknown titles (section 6)."""

import pytest
from pay_case import NOW, make_run, person

from pay_reference.model import Refused, title_key
from pay_reference.suggestions import Suggestion


def unknown_title():
    return make_run([person(title="Clk II")])


def test_a_suggestion_changes_nothing_by_itself():
    run = unknown_title()
    Suggestion("Clk II", "CLERK", "looks like clerk")
    run.calculate()
    assert run.lines[0].code_text == "P01"


def test_accepting_adds_an_ordinary_title():
    run = unknown_title()
    suggestion = Suggestion("clk  ii", "CLERK", "looks like clerk")
    suggestion.accept(run.data, "hr", NOW)
    assert (suggestion.status, suggestion.decided_by, suggestion.decided_at) == ("Accepted", "hr", NOW)
    entry = run.data.title_map[title_key("CLK II")]
    assert (entry.role, entry.approved_by, entry.approved_at) == ("CLERK", "hr", NOW)
    run.calculate()
    assert (run.lines[0].role, run.lines[0].status) == ("CLERK", "Calculated")


def test_rejecting_stores_who_and_when_and_maps_nothing():
    run = unknown_title()
    suggestion = Suggestion("Clk II", "CLERK", "looks like clerk")
    suggestion.reject("hr", NOW)
    assert (suggestion.status, suggestion.decided_by, suggestion.decided_at) == ("Rejected", "hr", NOW)
    assert title_key("Clk II") not in run.data.title_map


def test_a_suggestion_without_a_role_cannot_be_accepted():
    run = unknown_title()
    suggestion = Suggestion("Clk II", "", "no idea")
    with pytest.raises(Refused, match="without a role"):
        suggestion.accept(run.data, "hr", NOW)
    assert suggestion.status == "New" and title_key("Clk II") not in run.data.title_map


def test_a_mapped_title_cannot_be_accepted_again():
    run = unknown_title()
    suggestion = Suggestion(" CLERK ", "LEAD-HAND", "typed in capitals")
    with pytest.raises(Refused, match="already mapped"):
        suggestion.accept(run.data, "hr", NOW)
    assert run.data.title_map["clerk"].role == "CLERK" and suggestion.status == "New"


def test_a_blank_title_cannot_be_mapped():
    with pytest.raises(Refused, match="blank title"):
        Suggestion("  ", "CLERK", "everybody is a clerk").accept(unknown_title().data, "hr", NOW)


def test_a_suggestion_is_decided_once():
    suggestion = Suggestion("Clk II", "CLERK", "looks like clerk")
    suggestion.reject("hr", NOW)
    with pytest.raises(Refused, match="already rejected"):
        suggestion.accept(unknown_title().data, "hr", NOW)
