"""A small stand-in for standard D365 journal posting.

It does what the standard does with the fields the migration sets, and nothing
more: a customer or vendor line posts to the control account of its posting
profile and to its offset account, in accounting currency at the line's rate.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from .journals import LEDGER_JOURNAL, Journal, JournalLine
from .model import Dataset, key, round_money


class PostingError(Exception):
    pass


@dataclass(frozen=True)
class LedgerEntry:
    voucher: str
    main_account: str
    department: str
    amount: Decimal  # accounting currency, debit positive


@dataclass(frozen=True)
class PartyTransaction:
    party_type: str
    party: str
    voucher: str
    invoice: str
    currency: str
    amount_currency: Decimal
    amount: Decimal  # accounting currency, debit positive


@dataclass
class Books:
    ledger: list[LedgerEntry] = field(default_factory=list)
    parties: list[PartyTransaction] = field(default_factory=list)


def post_journal(journal: Journal, data: Dataset, books: Books) -> None:
    if journal.posted:
        raise PostingError(f"{journal.name} journal is already posted")
    ledger, parties = [], []
    for line in journal.lines:
        _post_line(line, data, ledger, parties)
    _require_balanced_vouchers(ledger)
    books.ledger.extend(ledger)
    books.parties.extend(parties)
    journal.posted = True


def post_all(journals: dict[str, Journal], data: Dataset) -> Books:
    books = Books()
    for journal in journals.values():
        post_journal(journal, data, books)
    return books


def _post_line(line: JournalLine, data: Dataset, ledger: list, parties: list) -> None:
    amount = round_money((line.debit - line.credit) * line.exchange_rate)
    account, department = line.account, line.department
    if line.account_type != LEDGER_JOURNAL:
        party = data.target.parties(line.account_type).get(key(line.account))
        account = data.target.posting_profiles.get((line.account_type, key(line.posting_profile)))
        if party is None or account is None:
            raise PostingError(f"voucher {line.voucher}: unknown {line.account_type.lower()} or posting profile")
        department = party.default_department
        parties.append(
            PartyTransaction(
                line.account_type, party.account, line.voucher, line.invoice,
                line.currency, line.debit - line.credit, amount,
            )
        )
    ledger.append(LedgerEntry(line.voucher, account, department, amount))
    if line.offset_account:
        ledger.append(LedgerEntry(line.voucher, line.offset_account, department, -amount))


def _require_balanced_vouchers(entries: list[LedgerEntry]) -> None:
    balance: dict[str, Decimal] = defaultdict(Decimal)
    for entry in entries:
        balance[entry.voucher] += entry.amount
    unbalanced = sorted(voucher for voucher, amount in balance.items() if amount != 0)
    if unbalanced:
        raise PostingError(f"voucher {unbalanced[0]} does not balance")
