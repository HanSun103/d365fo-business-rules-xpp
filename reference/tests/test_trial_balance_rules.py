"""Section 3, trial balance rows. Expected codes are read off RULES.md by hand."""

from conftest import make_data, tb

from obm_reference.model import MapRow
from obm_reference.validation import validate_trial_balance


def results(rows, account_map=None):
    data = make_data(trial_balance=rows, account_map=account_map)
    return {r.line_number: (r.status, r.code_text) for r in validate_trial_balance(data)}


def test_plain_debit_and_credit_rows_are_valid():
    assert results([tb(1, "1000", debit="10.00"), tb(2, "3100", "SALES", credit="10.00")]) == {
        1: ("Valid", ""),
        2: ("Valid", ""),
    }


def test_zero_row_without_a_code_is_skipped():
    assert results([tb(1, "1000")]) == {1: ("Skipped", "")}


def test_zero_row_with_a_code_is_rejected_not_skipped():
    assert results([tb(1, "8888")]) == {1: ("Rejected", "T01")}


def test_t01_account_not_in_map():
    assert results([tb(1, "8888", debit="10.00")]) == {1: ("Rejected", "T01")}


def test_account_lookup_ignores_case():
    assert results([tb(1, "cash-a", debit="10.00")]) == {1: ("Valid", "")}


def test_t02_negative_debit():
    assert results([tb(1, "1000", debit="-0.01")]) == {1: ("Rejected", "T02")}


def test_t02_negative_credit():
    assert results([tb(1, "1000", credit="-0.01")]) == {1: ("Rejected", "T02")}


def test_t02_debit_and_credit_both_non_zero():
    assert results([tb(1, "1000", debit="10.00", credit="0.01")]) == {1: ("Rejected", "T02")}


def test_t03_every_copy_is_rejected():
    rows = [tb(1, "1000", "SALES", debit="10.00"), tb(2, "1000", "SALES", debit="5.00"), tb(3, "1000", "OPS", debit="1.00")]
    assert results(rows) == {1: ("Rejected", "T03"), 2: ("Rejected", "T03"), 3: ("Valid", "")}


def test_t03_ignores_case_of_account_and_department():
    rows = [tb(1, "Cash-A", "SALES", debit="10.00"), tb(2, "CASH-a", "sales", debit="5.00")]
    assert results(rows) == {1: ("Rejected", "T03"), 2: ("Rejected", "T03")}


def test_t03_two_blank_departments_are_the_same_key():
    rows = [tb(1, "1000", "", debit="10.00"), tb(2, "1000", "", credit="5.00")]
    assert results(rows) == {1: ("Rejected", "T03"), 2: ("Rejected", "T03")}


def test_t03_same_account_in_different_departments_is_fine():
    rows = [tb(1, "1000", "", debit="10.00"), tb(2, "1000", "SALES", debit="5.00")]
    assert results(rows) == {1: ("Valid", ""), 2: ("Valid", "")}


def test_t04_unknown_or_inactive_department():
    # RND exists in D365 but is not active, so it is not among the active values.
    assert results([tb(1, "1000", "RND", debit="10.00")]) == {1: ("Rejected", "T04")}


def test_t04_blank_department_is_allowed():
    assert results([tb(1, "1000", "", debit="10.00")]) == {1: ("Valid", "")}


def test_t04_department_lookup_ignores_case():
    assert results([tb(1, "1000", "Sales", debit="10.00")]) == {1: ("Valid", "")}


def test_t05_mapped_main_account_missing_in_d365():
    account_map = [MapRow("1000", "Ledger", "119999")]
    assert results([tb(1, "1000", debit="10.00")], account_map) == {1: ("Rejected", "T05")}


def test_t05_applies_to_a_control_treatment_too():
    account_map = [MapRow("1200", "CustomerControl", "129999")]
    assert results([tb(1, "1200", debit="10.00")], account_map) == {1: ("Rejected", "T05")}


def test_t06_ledger_account_mapped_to_clearing():
    account_map = [MapRow("1000", "Ledger", "999000")]
    assert results([tb(1, "1000", debit="10.00")], account_map) == {1: ("Rejected", "T06")}


def test_t06_ledger_account_mapped_to_a_control_account():
    account_map = [MapRow("1000", "Ledger", "120000"), MapRow("1200", "CustomerControl", "120000")]
    assert results([tb(1, "1000", debit="10.00"), tb(2, "1200", debit="5.00")], account_map) == {
        1: ("Rejected", "T06"),
        2: ("Valid", ""),
    }


def test_t06_retained_earnings_account_mapped_to_vendor_control_account():
    account_map = [MapRow("4000", "RetainedEarnings", "200000"), MapRow("2000", "VendorControl", "200000")]
    assert results([tb(1, "4000", credit="10.00")], account_map) == {1: ("Rejected", "T06")}


def test_t06_does_not_apply_to_the_control_rows_themselves():
    assert results([tb(1, "1200", debit="10.00"), tb(2, "2000", credit="10.00")]) == {
        1: ("Valid", ""),
        2: ("Valid", ""),
    }


def test_t05_and_t06_can_apply_to_the_same_row():
    account_map = [MapRow("1000", "Ledger", "129999"), MapRow("1200", "CustomerControl", "129999")]
    assert results([tb(1, "1000", debit="10.00")], account_map) == {1: ("Rejected", "T05;T06")}


def test_all_codes_that_apply_are_joined_in_code_order():
    rows = [
        tb(1, "8888", "RND", debit="10.00", credit="-1.00"),
        tb(2, "8888", "rnd", debit="1.00"),
    ]
    assert results(rows) == {1: ("Rejected", "T01;T02;T03;T04"), 2: ("Rejected", "T01;T03;T04")}
