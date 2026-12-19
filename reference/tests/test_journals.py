"""Section 5. The expected lines are worked out by hand from the small batch in conftest."""

from datetime import date
from decimal import Decimal as D

import pytest
from conftest import CUTOVER, item, make_data, tb

from obm_reference.batch import Batch, BatchError
from obm_reference.journals import build_journals, ledger_groups
from obm_reference.validation import validate


def ledger_lines(data):
    journal = build_journals(data, validate(data))["Ledger"]
    return [(l.account, l.department, l.debit, l.credit) for l in journal.lines]


def test_ledger_journal_of_the_small_batch(small_batch):
    # 1200 and 2000 go to clearing: 1,125.00 - 400.00. 4000 and 6000 close to 310000 with 3100.
    assert ledger_lines(small_batch) == [
        ("110100", "", D("775.00"), D("0.00")),
        ("110100", "SALES", D("300.00"), D("0.00")),
        ("310000", "", D("0.00"), D("1800.00")),
        ("999000", "", D("725.00"), D("0.00")),
    ]


def test_ledger_lines_share_one_voucher_date_and_currency(small_batch):
    lines = build_journals(small_batch, validate(small_batch))["Ledger"].lines
    assert {(l.voucher, l.trans_date, l.currency, l.exchange_rate, l.offset_account) for l in lines} == {
        ("OBM-GL-000001", CUTOVER, "CAD", D(1), "")
    }


def test_many_legacy_accounts_sum_into_one_main_account():
    rows = [tb(1, "1000", debit="70.00"), tb(2, "1001", debit="30.00"), tb(3, "3100", credit="100.00")]
    assert ledger_lines(make_data(rows)) == [
        ("110100", "", D("100.00"), D("0.00")),
        ("310000", "", D("0.00"), D("100.00")),
    ]


def test_ledger_treatment_keeps_the_department_in_d365_spelling():
    rows = [tb(1, "1000", "ops", debit="70.00"), tb(2, "3100", "Sales", credit="70.00")]
    assert ledger_lines(make_data(rows)) == [
        ("110100", "OPS", D("70.00"), D("0.00")),
        ("310000", "SALES", D("0.00"), D("70.00")),
    ]


def test_retained_earnings_treatment_drops_the_department():
    rows = [tb(1, "6000", "SALES", debit="70.00"), tb(2, "6000", "OPS", debit="30.00"), tb(3, "4000", "", credit="100.50"),
            tb(4, "1000", "", debit="0.50")]
    assert ledger_lines(make_data(rows)) == [
        ("110100", "", D("0.50"), D("0.00")),
        ("310000", "", D("0.00"), D("0.50")),
    ]


def test_control_treatments_go_to_clearing_without_department():
    rows = [tb(1, "1200", "SALES", debit="100.00"), tb(2, "2000", "OPS", credit="40.00"), tb(3, "3100", credit="60.00")]
    items = [item(1, "Customer", "C1", amount="100.00"), item(2, "Vendor", "V1", amount="40.00")]
    assert ledger_lines(make_data(rows, items)) == [
        ("310000", "", D("0.00"), D("60.00")),
        ("999000", "", D("60.00"), D("0.00")),
    ]


def test_group_that_nets_to_zero_is_left_out():
    rows = [tb(1, "1000", "SALES", debit="50.00"), tb(2, "1001", "SALES", credit="50.00"),
            tb(3, "1000", "OPS", debit="5.00"), tb(4, "3100", credit="5.00")]
    assert ledger_lines(make_data(rows)) == [
        ("110100", "OPS", D("5.00"), D("0.00")),
        ("310000", "", D("0.00"), D("5.00")),
    ]


def test_only_valid_rows_are_grouped():
    # Line 2 is rejected (T04) and line 3 is skipped; neither reaches a group.
    data = make_data([tb(1, "1000", debit="10.00"), tb(2, "1000", "RND", debit="7.00"), tb(3, "3100")])
    assert ledger_groups(data, validate(data).trial_balance) == {("110100", ""): D("10.00")}


def test_customer_journal_lines(small_batch):
    (line,) = build_journals(small_batch, validate(small_batch))["Customer"].lines
    assert (line.account_type, line.account, line.debit, line.credit) == ("Customer", "C2", D("900.00"), D("0.00"))
    assert (line.currency, line.exchange_rate, line.offset_account) == ("USD", D("1.25"), "999000")
    assert (line.invoice, line.document_date, line.due_date) == ("INV-1", date(2026, 12, 1), date(2026, 12, 31))
    assert (line.trans_date, line.posting_profile, line.voucher) == (CUTOVER, "GEN", "OBM-AR-000001")


def test_vendor_invoice_is_a_credit_and_vendor_credit_note_a_debit(small_batch):
    lines = build_journals(small_batch, validate(small_batch))["Vendor"].lines
    assert [(l.account, l.debit, l.credit, l.voucher) for l in lines] == [
        ("V1", D("0.00"), D("450.00"), "OBM-AP-000001"),
        ("V2", D("50.00"), D("0.00"), "OBM-AP-000002"),
    ]


def test_customer_credit_note_is_a_credit():
    rows = [tb(1, "1200", credit="20.00"), tb(2, "3100", debit="20.00")]
    data = make_data(rows, [item(1, "Customer", "C1", amount="-20.00")])
    (line,) = build_journals(data, validate(data))["Customer"].lines
    assert (line.debit, line.credit) == (D("0.00"), D("20.00"))


def test_party_lines_are_ordered_by_line_number_with_one_voucher_each():
    rows = [tb(1, "1200", debit="30.00"), tb(2, "3100", credit="30.00")]
    items = [item(9, "Customer", "c2", amount="10.00"), item(3, "Customer", "C1", amount="20.00")]
    data = make_data(rows, items)
    lines = build_journals(data, validate(data))["Customer"].lines
    assert [(l.voucher, l.account, l.debit) for l in lines] == [
        ("OBM-AR-000001", "C1", D("20.00")),
        ("OBM-AR-000002", "C2", D("10.00")),
    ]


def test_journal_that_would_have_no_lines_is_not_created():
    # No open items at all: only the ledger journal exists.
    data = make_data([tb(1, "1000", debit="10.00"), tb(2, "3100", credit="10.00")])
    assert list(build_journals(data, validate(data))) == ["Ledger"]
    # Customer items only.
    rows = [tb(1, "1200", debit="100.00"), tb(2, "3100", credit="100.00")]
    data = make_data(rows, [item(1, "Customer", "C1", amount="100.00")])
    assert list(build_journals(data, validate(data))) == ["Ledger", "Customer"]
    # Every group nets to zero, so even the ledger journal has no lines; the vendor journal still has two.
    rows = [tb(1, "1000", debit="10.00"), tb(2, "1001", credit="10.00")]
    data = make_data(rows, [item(1, "Vendor", "V1", amount="5.00"), item(2, "Vendor", "V1", amount="-5.00")])
    assert validate(data).passed
    assert list(build_journals(data, validate(data))) == ["Vendor"]


def test_nothing_is_journalized_when_a_gate_fires(small_batch):
    small_batch.trial_balance.append(tb(8, "8888"))
    batch = Batch(small_batch)
    with pytest.raises(BatchError, match="B01"):
        batch.create_journals()
    assert batch.journals is None


def test_creating_journals_twice_is_refused(small_batch):
    batch = Batch(small_batch)
    journals = batch.create_journals()
    assert set(journals) == {"Ledger", "Customer", "Vendor"}
    assert not any(j.posted for j in journals.values())
    with pytest.raises(BatchError, match="already created"):
        batch.create_journals()


def test_journal_creation_validates_again(small_batch):
    batch = Batch(small_batch)
    assert batch.validate().passed
    small_batch.trial_balance[0] = tb(1, "1000", debit="775.01")  # changed after validation
    with pytest.raises(BatchError, match="B02"):
        batch.create_journals()
