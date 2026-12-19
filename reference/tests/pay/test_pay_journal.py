"""Journal and reconciliation (section 7)."""

from dataclasses import replace
from decimal import Decimal as D

import pytest
from pay_case import END, NOW, REVIEWER, approved_file, make_run, person

from pay_reference.journal import Books, LedgerEntry, post_journal
from pay_reference.model import Refused


def three_departments():
    """SALES 200.00 + 100.00, OPS 200.00, and ADMIN with one line approved at 0.00."""
    run = make_run(
        [person(1, department="SALES"), person(2), person(3, department="sales", hours="5"), person(4, department="ADMIN")],
        approved={"E1": "200.00", "E2": "200.00", "E3": "100.00", "E4": "0.00"},
    )
    run.approve(run.lines[3], D("0.00"), "on leave", REVIEWER, NOW)
    return run


def posted(run):
    books = Books()
    post_journal(run.create_journal(), books)
    return books


# --- journal ---


def test_one_debit_per_department_and_one_credit():
    journal = three_departments().create_journal()
    assert [(l.account, l.department, str(l.debit), str(l.credit)) for l in journal.lines] == [
        ("610000", "OPS", "200.00", "0.00"),
        ("610000", "SALES", "300.00", "0.00"),  # SALES and sales are one department; ADMIN sums to zero
        ("215000", "", "0.00", "500.00"),
    ]
    assert journal.name == "PAY" and not journal.posted
    assert {l.trans_date for l in journal.lines} == {END} and len({l.voucher for l in journal.lines}) == 1


def test_an_approved_line_pays_its_approved_once_amount():
    run = make_run(approved={"E1": "199.99"})
    run.approve(run.lines[0], D("150.00"), "agreed", REVIEWER, NOW)
    assert [(l.debit, l.credit) for l in run.create_journal().lines] == [(D("150.00"), 0), (0, D("150.00"))]


def test_no_journal_while_a_line_is_open():
    run = make_run([person(1), person(2, title="?")])
    with pytest.raises(Refused, match="lines still open: 1"):
        run.create_journal()
    assert run.journal is None and run.status == "Open"


def test_no_journal_when_nobody_is_paid():
    run = make_run(approved={"E1": "0.00"})
    run.approve(run.lines[0], D("0.00"), "on leave", REVIEWER, NOW)
    for nobody_paid in (run, make_run([])):
        with pytest.raises(Refused, match="no line pays"):
            nobody_paid.create_journal()


def test_the_run_is_calculated_again_before_the_journal():
    run = make_run()
    run.data.employees[0] = replace(run.data.employees[0], hours=D("9"))  # 180.00 against 200.00
    assert run.lines[0].status == "Calculated"
    with pytest.raises(Refused, match="open"):
        run.create_journal()
    assert run.journal is None and run.lines[0].code_text == "P08"


def test_a_decision_that_lapses_at_that_moment_stops_the_journal():
    run = make_run(approved={"E1": "199.99"})
    run.approve(run.lines[0], D("200.00"), "agreed", REVIEWER, NOW)
    run.data.approved.update(approved_file({"E1": "150.00"}))
    with pytest.raises(Refused, match="open"):
        run.create_journal()


def test_a_run_gets_one_journal_and_nothing_changes_afterwards():
    run = make_run([person(1), person(2)], approved={"E1": "200.00", "E2": "199.99"})
    seen = run.lines[1]
    run.approve(seen, D("200.00"), "agreed", REVIEWER, NOW)
    run.create_journal()
    assert run.status == "JournalCreated"
    lines = run.lines
    for action in (run.create_journal, run.calculate, lambda: run.approve(seen, D("1.00"), "again", REVIEWER, NOW)):
        with pytest.raises(Refused, match="already has its journal"):
            action()
    assert run.lines is lines and len(run.decisions) == 1


# --- posting ---


def test_posting_happens_once_and_only_in_balance():
    journal, books = make_run().create_journal(), Books()
    journal.lines[0].debit += 1
    with pytest.raises(Refused, match="balance"):
        post_journal(journal, books)
    journal.lines[0].debit -= 1
    post_journal(journal, books)
    with pytest.raises(Refused, match="already posted"):
        post_journal(journal, books)
    assert len(books.ledger) == 2


# --- reconciliation ---


def differences(result):
    return {(l.check, l.account, l.department): str(l.difference) for l in result.differences}


def test_a_posted_journal_reconciles():
    run = three_departments()
    result = run.reconcile(posted(run))
    assert [(l.check, l.account, l.department, l.expected, l.posted) for l in result.lines] == [
        ("Expense", "610000", "OPS", D("200.00"), D("200.00")),
        ("Expense", "610000", "SALES", D("300.00"), D("300.00")),
        ("Accrual", "215000", "", D("-500.00"), D("-500.00")),
    ]
    assert result.status == run.status == "Reconciled"


def test_there_is_nothing_to_reconcile_without_a_journal():
    with pytest.raises(Refused, match="no journal"):
        make_run().reconcile(Books())


def test_an_unposted_journal_is_missing_everywhere():
    run = make_run()
    run.create_journal()
    result = run.reconcile(Books())
    assert differences(result) == {("Expense", "610000", "OPS"): "-200.00", ("Accrual", "215000", ""): "200.00"}
    assert run.status == "JournalCreated"


def test_matching_balances_are_not_enough_if_the_journal_is_not_posted():
    run = make_run()
    run.create_journal()
    elsewhere = Books([LedgerEntry("X", "610000", "OPS", D("200.00")), LedgerEntry("X", "215000", "", D("-200.00"))])
    result = run.reconcile(elsewhere)
    assert result.differences == [] and result.status == "JournalCreated"


def test_postings_nobody_expected_are_found():
    run = make_run()
    books = posted(run)
    books.ledger += [LedgerEntry("X", "610000", "SALES", D("5.00")), LedgerEntry("X", "110100", "", D("-5.00"))]
    result = run.reconcile(books)
    assert differences(result) == {("Expense", "610000", "SALES"): "5.00", ("Expense", "110100", ""): "-5.00"}


def test_the_accrual_account_is_compared_in_total():
    run = make_run()
    books = posted(run)
    books.ledger += [LedgerEntry("X", "215000", "OPS", D("5.00")), LedgerEntry("X", "215000", "", D("-5.00"))]
    assert run.reconcile(books).status == "Reconciled"


def test_a_later_difference_takes_the_status_back():
    run = make_run()
    books = posted(run)
    run.reconcile(books)
    assert run.status == "Reconciled"
    books.ledger.append(LedgerEntry("X", "610000", "OPS", D("0.01")))
    run.reconcile(books)
    assert run.status == "JournalCreated"
    books.ledger.pop()
    run.reconcile(books)
    assert run.status == "Reconciled"
