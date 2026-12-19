"""The posting stand-in: control account from the posting profile, offset to clearing, amount at the line rate."""

from decimal import Decimal as D

import pytest
from conftest import CUTOVER

from obm_reference.batch import Batch
from obm_reference.journals import Journal, JournalLine
from obm_reference.posting import Books, PostingError, post_all, post_journal


def ledger_line(account, debit="0.00", credit="0.00", voucher="V1", **more):
    return JournalLine(voucher, CUTOVER, "Ledger", account, "", "CAD", D(debit), D(credit), **more)


def party_line(account_type, account, debit="0.00", credit="0.00", currency="CAD", rate="1"):
    return JournalLine(
        "V1", CUTOVER, account_type, account, "", currency, D(debit), D(credit),
        exchange_rate=D(rate), offset_account="999000", invoice="INV-1", posting_profile="GEN",
    )


def posted(journal, data):
    books = Books()
    post_journal(journal, data, books)
    return books


def test_small_batch_ledger_entries(small_batch):
    books = post_all(Batch(small_batch).create_journals(), small_batch)
    assert [(e.voucher, e.main_account, e.department, e.amount) for e in books.ledger] == [
        ("OBM-GL-000001", "110100", "", D("775.00")),
        ("OBM-GL-000001", "110100", "SALES", D("300.00")),
        ("OBM-GL-000001", "310000", "", D("-1800.00")),
        ("OBM-GL-000001", "999000", "", D("725.00")),
        # USD 900.00 at 1.25; customer C2 brings its default department SALES.
        ("OBM-AR-000001", "120000", "SALES", D("1125.00")),
        ("OBM-AR-000001", "999000", "SALES", D("-1125.00")),
        ("OBM-AP-000001", "200000", "", D("-450.00")),
        ("OBM-AP-000001", "999000", "", D("450.00")),
        ("OBM-AP-000002", "200000", "OPS", D("50.00")),
        ("OBM-AP-000002", "999000", "OPS", D("-50.00")),
    ]
    assert sum(e.amount for e in books.ledger) == 0


def test_small_batch_party_transactions(small_batch):
    books = post_all(Batch(small_batch).create_journals(), small_batch)
    assert [(t.party_type, t.party, t.invoice, t.currency, t.amount_currency, t.amount) for t in books.parties] == [
        ("Customer", "C2", "INV-1", "USD", D("900.00"), D("1125.00")),
        ("Vendor", "V1", "INV-2", "CAD", D("-450.00"), D("-450.00")),
        ("Vendor", "V2", "INV-3", "CAD", D("50.00"), D("50.00")),
    ]


def test_accounting_amount_is_rounded_half_away_from_zero(small_batch):
    # 80.50 x 1.25 = 100.625 -> 100.63 as a debit and -100.63 as a credit.
    debit = posted(Journal("Customer", [party_line("Customer", "C1", debit="80.50", currency="USD", rate="1.25")]), small_batch)
    credit = posted(Journal("Vendor", [party_line("Vendor", "V1", credit="80.50", currency="USD", rate="1.25")]), small_batch)
    assert [e.amount for e in debit.ledger] == [D("100.63"), D("-100.63")]
    assert [e.amount for e in credit.ledger] == [D("-100.63"), D("100.63")]
    assert credit.parties[0].amount == D("-100.63")


def test_each_party_type_uses_its_own_posting_profile(small_batch):
    small_batch.target.posting_profiles[("Customer", "gen")] = "120500"
    customer = posted(Journal("Customer", [party_line("Customer", "C1", debit="10.00")]), small_batch)
    vendor = posted(Journal("Vendor", [party_line("Vendor", "V1", credit="10.00")]), small_batch)
    assert customer.ledger[0].main_account == "120500"
    assert vendor.ledger[0].main_account == "200000"


def test_ledger_line_with_an_offset_account_posts_both_sides(small_batch):
    books = posted(Journal("Ledger", [ledger_line("110100", debit="5.00", offset_account="999000")]), small_batch)
    assert [(e.main_account, e.amount) for e in books.ledger] == [("110100", D("5.00")), ("999000", D("-5.00"))]


def test_unbalanced_voucher_is_refused_and_nothing_is_posted(small_batch):
    journal = Journal("Ledger", [ledger_line("110100", debit="5.00"), ledger_line("310000", credit="4.99")])
    books = Books()
    with pytest.raises(PostingError, match="does not balance"):
        post_journal(journal, small_batch, books)
    assert books.ledger == [] and not journal.posted


def test_journal_cannot_be_posted_twice(small_batch):
    journal = Journal("Ledger", [ledger_line("110100", debit="5.00"), ledger_line("310000", credit="5.00")])
    books = posted(journal, small_batch)
    assert journal.posted
    with pytest.raises(PostingError, match="already posted"):
        post_journal(journal, small_batch, books)


def test_unknown_party_is_refused(small_batch):
    with pytest.raises(PostingError, match="unknown customer"):
        posted(Journal("Customer", [party_line("Customer", "C9", debit="10.00")]), small_batch)
