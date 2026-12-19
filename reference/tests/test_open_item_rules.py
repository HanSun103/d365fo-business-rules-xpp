"""Section 3, open item rows. Cutover is 31 December 2026, USD 1.25, EUR 1.5."""

from datetime import date

from conftest import item, make_data

from obm_reference.validation import validate_open_items


def results(items):
    return {r.line_number: (r.status, r.code_text) for r in validate_open_items(make_data(open_items=items))}


def test_plain_items_are_valid_for_both_party_types():
    assert results([item(1), item(2, "Vendor", "V1")]) == {1: ("Valid", ""), 2: ("Valid", "")}


def test_i01_unknown_customer():
    assert results([item(1, party="C9")]) == {1: ("Rejected", "I01")}


def test_i01_a_customer_account_is_not_a_vendor():
    assert results([item(1, "Vendor", "C1")]) == {1: ("Rejected", "I01")}


def test_party_lookup_ignores_case():
    assert results([item(1, party="c1")]) == {1: ("Valid", "")}


def test_i02_every_copy_is_rejected_whatever_the_case():
    items = [item(1, invoice="Inv-7"), item(2, invoice="INV-7"), item(3, invoice="INV-8")]
    assert results(items) == {1: ("Rejected", "I02"), 2: ("Rejected", "I02"), 3: ("Valid", "")}


def test_i02_same_invoice_for_another_party_or_party_type_is_fine():
    items = [item(1, "Customer", "C1", invoice="7"), item(2, "Customer", "C2", invoice="7"), item(3, "Vendor", "V1", invoice="7")]
    assert results(items) == {1: ("Valid", ""), 2: ("Valid", ""), 3: ("Valid", "")}


def test_i02_one_account_as_customer_and_as_vendor_are_two_parties():
    # X1 buys from us and sells to us. Its sales invoice 7 and its purchase invoice 7 are different documents.
    items = [item(1, "Customer", "X1", invoice="7"), item(2, "Vendor", "X1", invoice="7")]
    assert results(items) == {1: ("Valid", ""), 2: ("Valid", "")}


def test_blank_invoices_are_not_compared_as_duplicates():
    assert results([item(1, invoice=""), item(2, invoice="  ")]) == {1: ("Rejected", "I06"), 2: ("Rejected", "I06")}


def test_i03_invoice_dated_after_cutover():
    late = item(1, invoice_date=date(2027, 1, 1), due_date=date(2027, 1, 31))
    assert results([late]) == {1: ("Rejected", "I03")}


def test_invoice_dated_on_the_cutover_date_is_valid():
    assert results([item(1, invoice_date=date(2026, 12, 31), due_date=date(2026, 12, 31))]) == {1: ("Valid", "")}


def test_i04_currency_without_a_rate_and_i05_is_then_not_checked():
    # 100.00 GBP cannot be 100.00 CAD, but without a rate nobody can say so.
    assert results([item(1, currency="GBP", amount="100.00", accounting="100.00")]) == {1: ("Rejected", "I04")}


def test_accounting_currency_needs_no_rate_and_uses_1():
    assert results([item(1, currency="cad", amount="100.00", accounting="100.00")]) == {1: ("Valid", "")}
    assert results([item(1, currency="CAD", amount="100.00", accounting="100.01")]) == {1: ("Rejected", "I05")}


def test_i05_is_exact_to_the_cent():
    # 80.50 x 1.25 = 100.625, which rounds to 100.63.
    assert results([item(1, currency="USD", amount="80.50", accounting="100.63")]) == {1: ("Valid", "")}
    assert results([item(1, currency="USD", amount="80.50", accounting="100.62")]) == {1: ("Rejected", "I05")}
    assert results([item(1, currency="USD", amount="80.50", accounting="100.64")]) == {1: ("Rejected", "I05")}


def test_i05_rounds_a_credit_note_away_from_zero():
    # -80.50 x 1.25 = -100.625, which rounds to -100.63.
    assert results([item(1, currency="usd", amount="-80.50", accounting="-100.63")]) == {1: ("Valid", "")}
    assert results([item(1, currency="usd", amount="-80.50", accounting="-100.62")]) == {1: ("Rejected", "I05")}


def test_i05_compares_the_rounded_amount_not_the_raw_product():
    # 0.33 x 1.5 = 0.495, which rounds to 0.50.
    assert results([item(1, currency="EUR", amount="0.33", accounting="0.50")]) == {1: ("Valid", "")}


def test_i06_zero_amount_in_currency():
    assert results([item(1, amount="0.00", accounting="0.00")]) == {1: ("Rejected", "I06")}


def test_i06_blank_invoice():
    assert results([item(1, invoice="")]) == {1: ("Rejected", "I06")}


def test_negative_amount_is_a_credit_note_and_valid():
    assert results([item(1, amount="-0.01")]) == {1: ("Valid", "")}


def test_i07_due_date_before_invoice_date():
    early = item(1, invoice_date=date(2026, 12, 2), due_date=date(2026, 12, 1))
    assert results([early]) == {1: ("Rejected", "I07")}


def test_due_date_on_the_invoice_date_is_valid():
    assert results([item(1, invoice_date=date(2026, 12, 2), due_date=date(2026, 12, 2))]) == {1: ("Valid", "")}


def test_all_codes_that_apply_are_joined_in_code_order():
    items = [
        item(1, party="C9", invoice="X", currency="USD", amount="0.00", accounting="5.00",
             invoice_date=date(2027, 1, 2), due_date=date(2027, 1, 1)),
        item(2, party="c9", invoice="x", currency="GBP"),
    ]
    assert results(items) == {1: ("Rejected", "I01;I02;I03;I05;I06;I07"), 2: ("Rejected", "I01;I02;I04")}
