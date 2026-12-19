"""Faults after journal creation, on the clean sample.

The differences are worked out by hand from data/clean: journal line 1 of the
customer journal is C-1001 for 18,450.00 CAD, line 1 of the vendor journal is
V-2001 for 22,750.00 CAD, the first foreign vendor line is USD 18,875.00.
"""

from decimal import Decimal as D

import pytest
from conftest import ROOT

from obm_reference.faults import FAULTS, Fault, detected, run_with_fault
from obm_reference.loader import load_dataset

EXPECTED_DIFFERENCES = {
    "amount_edited": {
        ("Control", "120000", "", ""): "100.00",
        ("Clearing", "999000", "", ""): "-100.00",
        ("Customer", "", "", "C-1001"): "100.00",
    },
    "line_deleted": {
        ("Control", "200000", "", ""): "22750.00",
        ("Clearing", "999000", "", ""): "-22750.00",
        ("Vendor", "", "", "V-2001"): "22750.00",
    },
    "wrong_customer": {
        ("Customer", "", "", "C-1001"): "-18450.00",
        ("Customer", "", "", "C-1002"): "18450.00",
    },
    # Customers C-1001 and C-1007 bring departments SALES and SERVICE to the wrong account.
    "wrong_control_account": {
        ("MainAccount", "120500", "", ""): "171843.00",
        ("MainAccount", "120500", "SALES", ""): "24512.75",
        ("MainAccount", "120500", "SERVICE", ""): "35800.00",
        ("Control", "120000", "", ""): "-232155.75",
    },
    # 18,875.00 x 1.3842 = 26,126.775 -> 26,126.78, against 25,938.03 at the cutover rate.
    "wrong_exchange_rate": {
        ("Control", "200000", "", ""): "-188.75",
        ("Clearing", "999000", "", ""): "188.75",
        ("Vendor", "", "", "V-2003"): "-188.75",
    },
    "wrong_department": {
        ("MainAccount", "130100", "ADMIN", ""): "451296.00",
        ("MainAccount", "130100", "OPS", ""): "-451296.00",
    },
    "journal_not_posted": {
        ("Control", "200000", "", ""): "109129.96",
        ("Clearing", "999000", "", ""): "-109129.96",
        ("Vendor", "", "", "V-2001"): "36605.60",
        ("Vendor", "", "", "V-2002"): "6295.15",
        ("Vendor", "", "", "V-2003"): "37836.05",
        ("Vendor", "", "", "V-2004"): "16348.26",
        ("Vendor", "", "", "V-2005"): "1284.33",
        ("Vendor", "", "", "V-2006"): "10760.57",
    },
    "extra_manual_line": {
        ("MainAccount", "110100", "", ""): "500.00",
        ("Clearing", "999000", "", ""): "-500.00",
    },
    "line_duplicated": {
        ("Control", "120000", "", ""): "18450.00",
        ("Clearing", "999000", "", ""): "-18450.00",
        ("Customer", "", "", "C-1001"): "18450.00",
    },
    "wrong_offset_account": {
        ("MainAccount", "110100", "", ""): "22750.00",
        ("Clearing", "999000", "", ""): "-22750.00",
    },
}


@pytest.fixture(scope="module")
def clean():
    return load_dataset(ROOT / "data" / "clean")


def test_every_fault_has_a_hand_worked_expectation():
    assert {f.name for f in FAULTS} == set(EXPECTED_DIFFERENCES)


def test_without_a_fault_the_batch_reconciles(clean):
    result = run_with_fault(clean, Fault("none", "nothing goes wrong", frozenset()))
    assert result.status == "Reconciled" and result.differences == []


@pytest.mark.parametrize("fault", FAULTS, ids=lambda f: f.name)
def test_fault_is_detected_by_the_expected_checks_and_no_others(clean, fault):
    result = run_with_fault(clean, fault)
    differences = {(l.check, l.main_account, l.department, l.party): l.difference for l in result.differences}
    assert differences == {where: D(amount) for where, amount in EXPECTED_DIFFERENCES[fault.name].items()}
    assert result.status == "JournalsCreated"
    assert result.failed_checks == fault.expected_checks
    assert detected(fault, result)


def test_unposted_journal_is_named(clean):
    fault = next(f for f in FAULTS if f.name == "journal_not_posted")
    assert run_with_fault(clean, fault).unposted_journals == ["Vendor"]


def test_injecting_a_fault_leaves_the_loaded_data_untouched(clean):
    fault = next(f for f in FAULTS if f.name == "wrong_control_account")
    run_with_fault(clean, fault)
    assert clean.target.posting_profiles[("Customer", "gen")] == "120000"
