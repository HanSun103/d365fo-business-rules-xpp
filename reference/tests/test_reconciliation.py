"""Section 6. Expected balances are worked out by hand from the small batch in conftest."""

from decimal import Decimal as D

from conftest import item, make_data, tb

from obm_reference.batch import Batch, run
from obm_reference.posting import Books, LedgerEntry, PartyTransaction, post_all, post_journal
from obm_reference.reconciliation import expected_balances, posted_balances, reconcile
from obm_reference.validation import validate


def posted_batch(data):
    batch = Batch(data)
    journals = batch.create_journals()
    return batch, journals, post_all(journals, data)


def by_key(lines):
    return {(l.check, l.main_account, l.department, l.party): (l.expected, l.posted, l.difference) for l in lines}


def test_expected_balances_of_the_small_batch(small_batch):
    assert expected_balances(small_batch, validate(small_batch)) == {
        ("MainAccount", "110100", "", ""): D("775.00"),
        ("MainAccount", "110100", "SALES", ""): D("300.00"),
        ("MainAccount", "310000", "", ""): D("-1800.00"),
        ("Control", "120000", "", ""): D("1125.00"),
        ("Control", "200000", "", ""): D("-400.00"),
        ("Clearing", "999000", "", ""): D("0.00"),
        ("Customer", "", "", "C2"): D("1125.00"),
        ("Vendor", "", "", "V1"): D("-450.00"),
        ("Vendor", "", "", "V2"): D("50.00"),
    }


def test_posted_batch_reconciles(small_batch):
    result = run(small_batch).reconciliation
    assert result.status == "Reconciled"
    assert result.differences == [] and result.unposted_journals == []
    assert len(result.lines) == 9


def test_control_and_clearing_are_compared_without_department(small_batch):
    # Customer C2 posts its 1,125.00 with department SALES; it still meets the expected control balance.
    _, _, books = posted_batch(small_batch)
    posted = posted_balances(small_batch, books)
    assert posted[("Control", "120000", "", "")] == D("1125.00")
    assert posted[("Control", "200000", "", "")] == D("-400.00")
    assert posted[("Clearing", "999000", "", "")] == D("0.00")
    assert not any(k[0] in ("Control", "Clearing") and k[2] for k in posted)


def test_main_accounts_are_compared_per_department(small_batch):
    batch, journals, books = posted_batch(small_batch)
    books.ledger.append(LedgerEntry("X", "110100", "SALES", D("-10.00")))
    books.ledger.append(LedgerEntry("X", "110100", "OPS", D("10.00")))
    result = reconcile(small_batch, batch.validation, journals, books)
    assert result.status == "JournalsCreated"
    assert by_key(result.differences) == {
        ("MainAccount", "110100", "OPS", ""): (D("0.00"), D("10.00"), D("10.00")),
        ("MainAccount", "110100", "SALES", ""): (D("300.00"), D("290.00"), D("-10.00")),
    }


def test_something_posted_but_not_expected_is_a_difference(small_batch):
    batch, journals, books = posted_batch(small_batch)
    books.ledger.append(LedgerEntry("X", "120500", "", D("0.01")))
    books.parties.append(PartyTransaction("Customer", "C1", "X", "INV-X", "CAD", D("0.01"), D("0.01")))
    result = reconcile(small_batch, batch.validation, journals, books)
    assert by_key(result.differences) == {
        ("MainAccount", "120500", "", ""): (D("0.00"), D("0.01"), D("0.01")),
        ("Customer", "", "", "C1"): (D("0.00"), D("0.01"), D("0.01")),
    }
    assert result.failed_checks == {"MainAccount", "Customer"}


def test_something_expected_but_not_posted_is_a_difference(small_batch):
    batch, journals, books = posted_batch(small_batch)
    books.parties = [t for t in books.parties if t.party != "V2"]
    result = reconcile(small_batch, batch.validation, journals, books)
    assert by_key(result.differences) == {("Vendor", "", "", "V2"): (D("50.00"), D("0.00"), D("-50.00"))}


def test_one_cent_on_the_clearing_account_is_a_difference(small_batch):
    batch, journals, books = posted_batch(small_batch)
    books.ledger.append(LedgerEntry("X", "999000", "OPS", D("-0.01")))
    result = reconcile(small_batch, batch.validation, journals, books)
    assert by_key(result.differences) == {("Clearing", "999000", "", ""): (D("0.00"), D("-0.01"), D("-0.01"))}
    assert result.status == "JournalsCreated"


def test_vendor_items_are_expected_as_a_credit(small_batch):
    expected = expected_balances(small_batch, validate(small_batch))
    assert expected[("Vendor", "", "", "V1")] < 0 < expected[("Customer", "", "", "C2")]


def test_batch_keeps_its_status_until_every_created_journal_is_posted(small_batch):
    batch = Batch(small_batch)
    journals = batch.create_journals()
    books = Books()
    post_journal(journals["Ledger"], small_batch, books)
    post_journal(journals["Customer"], small_batch, books)
    result = reconcile(small_batch, batch.validation, journals, books)
    assert result.unposted_journals == ["Vendor"]
    assert result.status == "JournalsCreated"
    # The control balances sit in clearing until the vendor journal brings them back out.
    assert by_key(result.differences)[("Clearing", "999000", "", "")] == (D("0.00"), D("-400.00"), D("-400.00"))


def test_batch_without_vendor_items_reconciles_on_two_journals():
    # No vendor journal is created, so there is nothing left to post after ledger and customer.
    rows = [tb(1, "1200", debit="100.00"), tb(2, "3100", credit="100.00")]
    data = make_data(rows, [item(1, "Customer", "C1", amount="100.00")])
    batch = Batch(data)
    journals = batch.create_journals()
    assert list(journals) == ["Ledger", "Customer"]
    books = Books()
    post_journal(journals["Ledger"], data, books)
    waiting = reconcile(data, batch.validation, journals, books)
    assert waiting.unposted_journals == ["Customer"] and waiting.status == "JournalsCreated"
    post_journal(journals["Customer"], data, books)
    result = reconcile(data, batch.validation, journals, books)
    assert result.status == "Reconciled" and result.unposted_journals == []
    assert by_key(result.lines) == {
        ("MainAccount", "310000", "", ""): (D("-100.00"), D("-100.00"), D("0.00")),
        ("Control", "120000", "", ""): (D("100.00"), D("100.00"), D("0.00")),
        ("Clearing", "999000", "", ""): (D("0.00"), D("0.00"), D("0.00")),
        ("Customer", "", "", "C1"): (D("100.00"), D("100.00"), D("0.00")),
    }


def test_posted_differences_keep_the_status_even_when_every_journal_is_posted(small_batch):
    batch, journals, books = posted_batch(small_batch)
    books.ledger.append(LedgerEntry("X", "110100", "", D("0.01")))
    result = reconcile(small_batch, batch.validation, journals, books)
    assert result.unposted_journals == [] and result.status == "JournalsCreated"


def test_unposted_journal_keeps_the_status_even_without_a_difference():
    # V1's invoice and credit note cancel out, so leaving the vendor journal unposted moves no balance.
    rows = [tb(1, "1000", debit="10.00"), tb(2, "3100", credit="10.00")]
    data = make_data(rows, [item(1, "Vendor", "V1", amount="5.00"), item(2, "Vendor", "V1", amount="-5.00")])
    batch = Batch(data)
    journals = batch.create_journals()
    books = Books()
    post_journal(journals["Ledger"], data, books)
    result = reconcile(data, batch.validation, journals, books)
    assert result.differences == [] and result.unposted_journals == ["Vendor"]
    assert result.status == "JournalsCreated"
    post_journal(journals["Vendor"], data, books)
    assert reconcile(data, batch.validation, journals, books).status == "Reconciled"


def test_reconciled_batch_goes_back_to_journals_created_in_a_later_run(small_batch):
    batch, journals, books = posted_batch(small_batch)
    assert reconcile(small_batch, batch.validation, journals, books).status == "Reconciled"
    # Someone posts 25.00 more to the bank account against clearing after the batch was reconciled.
    books.ledger.append(LedgerEntry("LATER-1", "110100", "", D("25.00")))
    books.ledger.append(LedgerEntry("LATER-1", "999000", "", D("-25.00")))
    later = reconcile(small_batch, batch.validation, journals, books)
    assert later.status == "JournalsCreated"
    assert by_key(later.differences) == {
        ("MainAccount", "110100", "", ""): (D("775.00"), D("800.00"), D("25.00")),
        ("Clearing", "999000", "", ""): (D("0.00"), D("-25.00"), D("-25.00")),
    }
