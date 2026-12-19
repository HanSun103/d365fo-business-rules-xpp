"""Faults after journal creation, on the clean sample.

The differences are worked out by hand from the approved file: ADMIN is the first journal
line with 18,731.64, OPS the second, and the run pays 90,294.35.
"""

from decimal import Decimal as D

import pytest
from pay_case import ROOT

from pay_reference.faults import FAULTS, Fault, detected, run_with_fault
from pay_reference.loader import load_run

EXPECTED_DIFFERENCES = {
    "amount_edited": {("Expense", "ADMIN"): "100.00", ("Accrual", ""): "-100.00"},
    "wrong_department": {("Expense", "ADMIN"): "-18731.64", ("Expense", "OPS"): "18731.64"},
    "line_deleted": {("Expense", "ADMIN"): "-18731.64", ("Accrual", ""): "18731.64"},
    "not_posted": {
        ("Expense", "ADMIN"): "-18731.64",
        ("Expense", "OPS"): "-34903.93",
        ("Expense", "SALES"): "-21686.26",
        ("Expense", "SERVICE"): "-14972.52",
        ("Accrual", ""): "90294.35",
    },
    "extra_line": {("Expense", ""): "500.00", ("Accrual", ""): "-500.00"},
}


@pytest.fixture(scope="module")
def clean():
    return load_run(ROOT / "data" / "pay" / "clean")


def test_every_fault_has_a_hand_worked_expectation():
    assert {f.name for f in FAULTS} == set(EXPECTED_DIFFERENCES)


def test_without_a_fault_the_run_reconciles(clean):
    result = run_with_fault(clean, Fault("none", "nothing goes wrong", frozenset()))
    assert result.status == "Reconciled" and result.differences == []


@pytest.mark.parametrize("fault", FAULTS, ids=lambda f: f.name)
def test_fault_is_detected_by_the_expected_checks_and_no_others(clean, fault):
    result = run_with_fault(clean, fault)
    assert {(l.check, l.department): l.difference for l in result.differences} == {
        where: D(amount) for where, amount in EXPECTED_DIFFERENCES[fault.name].items()
    }
    assert result.status == "JournalCreated" and detected(fault, result)
