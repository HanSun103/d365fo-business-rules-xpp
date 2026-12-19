"""Section 4. Gates read all rows as loaded, in accounting currency, with no tolerance."""

from dataclasses import replace

from conftest import item, make_data, tb

from obm_reference.model import MapRow
from obm_reference.validation import validate

# Receivables 100.00 and payables 40.00, with matching open items.
BALANCED = [
    tb(1, "1200", debit="100.00"),
    tb(2, "2000", credit="40.00"),
    tb(3, "3100", credit="60.00"),
]
ITEMS = [item(1, "Customer", "C1", amount="100.00"), item(2, "Vendor", "V1", amount="40.00")]


def gates(rows, items):
    return validate(make_data(trial_balance=rows, open_items=items)).gates


def test_no_gate_fires_on_a_batch_that_ties():
    result = validate(make_data(trial_balance=BALANCED, open_items=ITEMS))
    assert result.gates == () and result.passed


def test_b01_one_rejected_row():
    assert gates(BALANCED + [tb(4, "8888")], ITEMS) == ("B01",)


def test_b01_a_rejected_open_item_counts_too():
    # A blank invoice rejects the row, but its amount still counts towards B03.
    items = [item(1, "Customer", "C1", invoice="", amount="100.00"), ITEMS[1]]
    assert gates(BALANCED, items) == ("B01",)


def test_a_skipped_row_does_not_fire_b01():
    assert gates(BALANCED + [tb(4, "1000")], ITEMS) == ()


def test_b02_one_cent_out_of_balance():
    rows = [tb(1, "1200", debit="100.00"), tb(2, "2000", credit="40.00"), tb(3, "3100", credit="59.99")]
    assert gates(rows, ITEMS) == ("B02",)


def test_b03_one_cent_between_customer_items_and_control_balance():
    items = [item(1, "Customer", "C1", amount="100.01"), ITEMS[1]]
    assert gates(BALANCED, items) == ("B03",)
    items = [item(1, "Customer", "C1", amount="99.99"), ITEMS[1]]
    assert gates(BALANCED, items) == ("B03",)


def test_b04_one_cent_between_vendor_items_and_control_balance():
    items = [ITEMS[0], item(2, "Vendor", "V1", amount="39.99")]
    assert gates(BALANCED, items) == ("B04",)


def test_b03_control_balance_is_debit_less_credit_over_all_control_rows():
    rows = [
        tb(1, "1200", "SALES", debit="130.00"),
        tb(2, "1200", "OPS", credit="30.00"),
        tb(3, "2000", credit="40.00"),
        tb(4, "3100", credit="60.00"),
    ]
    assert gates(rows, ITEMS) == ()


def test_b04_control_balance_is_credit_less_debit():
    # A vendor control account in debit means the vendors owe us: open items must be negative.
    rows = [tb(1, "2000", debit="25.00"), tb(2, "3100", credit="25.00")]
    assert gates(rows, [item(1, "Vendor", "V1", amount="-25.00")]) == ()
    assert gates(rows, [item(1, "Vendor", "V1", amount="25.00")]) == ("B04",)


def test_gates_use_the_accounting_amount_not_the_currency_amount():
    items = [item(1, "Customer", "C1", currency="USD", amount="80.00", accounting="100.00"), ITEMS[1]]
    assert gates(BALANCED, items) == ()


def test_gates_count_rejected_rows_as_loaded():
    # Line 4 is rejected (T02) yet its 10.00 on both sides stays in the totals: B02 must not fire.
    # The rejected open item (I01) still counts towards the customer total: B03 must not fire.
    rows = BALANCED + [tb(4, "1000", debit="10.00", credit="10.00")]
    items = [item(1, "Customer", "C9", amount="100.00"), ITEMS[1]]
    assert gates(rows, items) == ("B01",)


def test_a_row_with_an_unmapped_account_is_in_no_control_balance():
    rows = [tb(1, "8888", debit="100.00"), tb(2, "2000", credit="40.00"), tb(3, "3100", credit="60.00")]
    assert gates(rows, ITEMS) == ("B01", "B03")


def test_b05_no_trial_balance_rows():
    assert gates([], []) == ("B05",)


def test_b06_clearing_account_missing_in_d365():
    data = make_data(trial_balance=BALANCED, open_items=ITEMS)
    del data.target.main_accounts["999000"]
    assert validate(data).gates == ("B06",)


def test_b06_clearing_account_lookup_ignores_case():
    data = make_data(trial_balance=BALANCED, open_items=ITEMS)
    data.target.main_accounts = {"110100": "110100", "120000": "120000", "200000": "200000", "310000": "310000", "clr": "CLR"}
    assert validate(data).gates == ("B06",)
    data.settings = replace(data.settings, clearing_account="Clr")
    assert validate(data).gates == ()


def control_map(*rows):
    return [MapRow("3100", "Ledger", "310000"), *(MapRow(*row) for row in rows)]


def test_b07_two_main_accounts_for_customer_control():
    account_map = control_map(
        ("1200", "CustomerControl", "120000"), ("1210", "CustomerControl", "120500"), ("2000", "VendorControl", "200000")
    )
    rows = [tb(1, "1200", debit="60.00"), tb(2, "1210", debit="40.00"), tb(3, "2000", credit="40.00"), tb(4, "3100", credit="60.00")]
    assert validate(make_data(rows, ITEMS, account_map)).gates == ("B07",)


def test_b07_two_main_accounts_for_vendor_control():
    account_map = control_map(
        ("1200", "CustomerControl", "120000"), ("2000", "VendorControl", "200000"), ("2010", "VendorControl", "120500")
    )
    assert validate(make_data(BALANCED, ITEMS, account_map)).gates == ("B07",)


def test_b07_fires_on_the_map_alone_even_if_no_row_uses_the_second_account():
    account_map = control_map(("1200", "CustomerControl", "120000"), ("1210", "CustomerControl", "120500"))
    rows = [tb(1, "1200", debit="100.00"), tb(2, "3100", credit="100.00")]
    assert validate(make_data(rows, [ITEMS[0]], account_map)).gates == ("B07",)


def test_b07_two_legacy_accounts_on_one_control_account_are_fine():
    account_map = control_map(
        ("1200", "CustomerControl", "120000"), ("1210", "CustomerControl", "120000"), ("2000", "VendorControl", "200000")
    )
    rows = [tb(1, "1200", debit="60.00"), tb(2, "1210", debit="40.00"), tb(3, "2000", credit="40.00"), tb(4, "3100", credit="60.00")]
    assert validate(make_data(rows, ITEMS, account_map)).gates == ()


def test_b07_one_account_per_party_type_is_fine_and_a_map_without_control_rows_too():
    assert validate(make_data(BALANCED, ITEMS)).gates == ()  # 120000 for customers, 200000 for vendors
    rows = [tb(1, "1000", debit="5.00"), tb(2, "3100", credit="5.00")]
    assert validate(make_data(rows, [], control_map(("1000", "Ledger", "110100")))).gates == ()


def test_all_eight_gates_can_fire_together():
    account_map = control_map(("1200", "CustomerControl", "120000"), ("1210", "CustomerControl", "120500"))
    data = make_data([], ITEMS, account_map)
    del data.target.main_accounts["999000"]
    assert validate(data).gates == ("B03", "B04", "B05", "B06", "B07", "B08")  # the map names no vendor control account
    data.trial_balance.append(tb(1, "8888", debit="1.00"))
    assert validate(data).gates == ("B01", "B02", "B03", "B04", "B06", "B07", "B08")


def test_b08_posting_profile_hits_another_account():
    data = make_data(BALANCED, ITEMS)
    data.target.posting_profiles[("Vendor", "gen")] = "120500"
    assert validate(data).gates == ("B08",)


def test_b08_posting_profile_does_not_exist():
    data = make_data(BALANCED, ITEMS)
    del data.target.posting_profiles[("Customer", "gen")]
    assert validate(data).gates == ("B08",)


def test_b08_ignores_a_party_type_without_open_items():
    data = make_data([tb(1, "1200", debit="100.00"), tb(2, "3100", credit="100.00")], [ITEMS[0]])
    del data.target.posting_profiles[("Vendor", "gen")]
    assert validate(data).gates == ()


def test_every_gate_that_applies_is_reported_in_order():
    rows = [tb(1, "8888", debit="1.00")]
    assert gates(rows, ITEMS) == ("B01", "B02", "B03", "B04")
    assert gates([], ITEMS) == ("B03", "B04", "B05")


def test_totals_are_reported():
    totals = validate(make_data(trial_balance=BALANCED, open_items=ITEMS)).totals
    assert (totals.debit, totals.credit) == (100, 100)
    assert (totals.customer_items, totals.customer_control) == (100, 100)
    assert (totals.vendor_items, totals.vendor_control) == (40, 40)
