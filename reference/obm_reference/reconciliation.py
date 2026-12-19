"""Compare what was posted with what the source rows say (section 6)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from .journals import Journal, ledger_groups
from .model import CUSTOMER, VALID, VENDOR, ZERO, Dataset, key
from .posting import Books
from .validation import Validation

MAIN_ACCOUNT = "MainAccount"
CONTROL = "Control"
CLEARING = "Clearing"
CHECKS = (MAIN_ACCOUNT, CONTROL, CLEARING, CUSTOMER, VENDOR)

RECONCILED = "Reconciled"
JOURNALS_CREATED = "JournalsCreated"  # the status a batch keeps until it reconciles

# (check, main account, department, party); unused parts are blank.
Key = tuple[str, str, str, str]


@dataclass(frozen=True)
class ReconLine:
    check: str
    main_account: str
    department: str
    party: str
    expected: Decimal
    posted: Decimal

    @property
    def difference(self) -> Decimal:
        return self.posted - self.expected


@dataclass(frozen=True)
class Reconciliation:
    lines: list[ReconLine]
    unposted_journals: list[str]

    @property
    def differences(self) -> list[ReconLine]:
        return [line for line in self.lines if line.difference != 0]

    @property
    def failed_checks(self) -> set[str]:
        return {line.check for line in self.differences}

    @property
    def status(self) -> str:
        """Batch status after this run. No status is kept between runs, so a batch that
        was Reconciled goes back to JournalsCreated as soon as a later run finds something."""
        return JOURNALS_CREATED if self.unposted_journals or self.differences else RECONCILED


def reconcile(data: Dataset, validation: Validation, journals: dict[str, Journal], books: Books) -> Reconciliation:
    expected = expected_balances(data, validation)
    posted = posted_balances(data, books)
    lines = [
        ReconLine(*where, expected.get(where, ZERO), posted.get(where, ZERO))
        for where in sorted(expected.keys() | posted.keys(), key=lambda k: (CHECKS.index(k[0]), k[1:]))
    ]
    return Reconciliation(lines, [j.name for j in journals.values() if not j.posted])


def expected_balances(data: Dataset, validation: Validation) -> dict[Key, Decimal]:
    clearing = data.settings.clearing_account
    expected: dict[Key, Decimal] = defaultdict(Decimal)
    expected[(CLEARING, clearing, "", "")] = ZERO
    for (main_account, department), amount in ledger_groups(data, validation.trial_balance).items():
        if key(main_account) != key(clearing):
            expected[(MAIN_ACCOUNT, main_account, department, "")] = amount
    valid = {r.line_number for r in validation.open_items if r.status == VALID}
    for item in data.open_items:
        if item.line_number in valid:
            # Debit positive: a customer item is a debit, a vendor item a credit.
            amount = item.amount_accounting if item.party_type == CUSTOMER else -item.amount_accounting
            party = data.target.parties(item.party_type)[key(item.party_account)].account
            expected[(item.party_type, "", "", party)] += amount
            for account in data.control_accounts(item.party_type):  # gate B07 allows one at most
                expected[(CONTROL, data.target.main_accounts[account], "", "")] += amount
    return dict(expected)


def posted_balances(data: Dataset, books: Books) -> dict[Key, Decimal]:
    clearing = key(data.settings.clearing_account)
    control_accounts = data.control_accounts()
    posted: dict[Key, Decimal] = defaultdict(Decimal)
    for entry in books.ledger:
        account = data.target.main_accounts.get(key(entry.main_account), entry.main_account)
        if key(account) == clearing:
            posted[(CLEARING, data.settings.clearing_account, "", "")] += entry.amount
        elif key(account) in control_accounts:
            posted[(CONTROL, account, "", "")] += entry.amount
        else:
            posted[(MAIN_ACCOUNT, account, entry.department, "")] += entry.amount
    for transaction in books.parties:
        posted[(transaction.party_type, "", "", transaction.party)] += transaction.amount
    return dict(posted)


