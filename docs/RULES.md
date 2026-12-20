# Business rules

This is the single source of truth for the project. The X++ model and the Python
reference check are both written from this page, by authors who did not see each
other's code. If the two disagree, this page decides.

## 1. Situation

Northlake Instruments Ltd. is a fictional Canadian distributor. It moves from a
legacy ERP to Dynamics 365 Finance on 1 January 2027. All data is synthetic.

| Setting | Value in the sample data |
|---|---|
| Legal entity | `NLK` |
| Accounting currency | `CAD` |
| Cutover date | 31 December 2026 |
| Financial dimension carried over | `Department` |
| Migration clearing account | `999000` |

The migration loads closing balances as of the cutover date:

- the legacy trial balance, in accounting currency;
- every open customer and vendor invoice and credit note, in its own currency.

## 2. Inputs

| Input | Fields |
|---|---|
| Account map | legacy account, treatment, D365 main account |
| Cutover rates | currency, rate (accounting currency per **1** unit of the currency) |
| Trial balance | line number, legacy account, department (may be blank), debit, credit |
| Open items | line number, party type, party account, invoice, invoice date, due date, currency, amount in currency, amount in accounting currency |

The import refuses rows that no rule could judge: a missing invoice date or due date, or an amount with
more than two decimals.

**Open item amounts** are what is still open, after part payments. The legacy system must have
revalued each item at the cutover rate before the extract. If it revalued only in total, the
correction belongs in the legacy books first, because there is no tolerance here.

**Open item signs.** A positive amount increases what is owed: the customer owes
us, or we owe the vendor. A credit note is negative. Both party types use the same
convention.

**Treatment** says what happens to a legacy account:

| Treatment | Meaning | Where the balance goes | Department |
|---|---|---|---|
| `Ledger` | ordinary balance sheet account | the mapped main account | kept |
| `RetainedEarnings` | revenue or expense account, closed at cutover | the mapped main account (retained earnings) | dropped |
| `CustomerControl` | accounts receivable control account | the **clearing account** | dropped |
| `VendorControl` | accounts payable control account | the **clearing account** | dropped |

For the two control treatments, the mapped main account is the D365 control account
that the posting profile is expected to hit. It is used in reconciliation only.

**Rounding** is to 2 decimals, half away from zero. The accounting currency has an
implied rate of 1 and needs no rate row.

**Codes, accounts, departments and keys** are compared without regard to upper or lower case
everywhere, as D365 does.

## 3. Row validation

A row gets **every** code that applies, in code order, joined with `;`. A row with
any code is `Rejected`. A trial balance row with debit and credit both zero and no
code is `Skipped`. Everything else is `Valid`.

### Trial balance rows

| Code | Rejected when |
|---|---|
| `T01` | the legacy account is not in the account map |
| `T02` | debit or credit is negative, or both are non-zero |
| `T03` | the same legacy account and department appears more than once (every copy is rejected, because nothing says which one is right) |
| `T04` | the department is not blank and is not an active dimension value in D365 |
| `T05` | the mapped main account does not exist in the D365 chart of accounts |
| `T06` | a `Ledger` or `RetainedEarnings` account is mapped to the clearing account, or to a main account that the map uses as a control account |

`T05` and `T06` need a mapping, so they cannot apply together with `T01`. `T05` covers
every treatment, control accounts included. In `T03` a blank department counts as a
value, so the same account with a blank department twice is a duplicate. `T03` and `T04` also
apply to rows whose department is dropped later: a wrong department means the extract is wrong.

### Open item rows

| Code | Rejected when |
|---|---|
| `I01` | the customer or vendor does not exist in D365 |
| `I02` | the same party type, party and invoice appears more than once (every copy is rejected; blank invoice numbers are not compared) |
| `I03` | the invoice date is after the cutover date |
| `I04` | the currency has no cutover rate |
| `I05` | `round(amount in currency x rate)` differs from the amount in accounting currency (not checked when `I04` applies, but checked for a zero amount) |
| `I06` | the invoice number is blank, or the amount in currency is zero |
| `I07` | the due date is before the invoice date |

## 4. Batch gates

The batch passes only if no gate fires. Every gate that applies is reported.

| Code | Fires when |
|---|---|
| `B01` | at least one row is rejected |
| `B02` | total debit differs from total credit in the trial balance |
| `B03` | customer open items do not equal the customer control balance (debit less credit) |
| `B04` | vendor open items do not equal the vendor control balance (credit less debit) |
| `B05` | the batch has no trial balance rows |
| `B06` | the clearing account does not exist in the D365 chart of accounts |
| `B07` | the account map names more than one main account for `CustomerControl`, or more than one for `VendorControl` |
| `B08` | a party type has open items, and the batch's posting profile for it does not exist or posts to a summary account that the map does not name as control account for that party type |

`B07` exists because open items do not say which control account they belong to. With
two possible accounts, reconciliation could not tell what to expect in each.

`B02` to `B04` use **all rows as loaded**, whatever their status, in accounting
currency. A control balance is the sum of all trial balance rows whose legacy
account has that control treatment. There is no tolerance: one cent fires the gate.

`B08` looks at every setup line of the posting profile. A profile that also posts some customer or
vendor groups elsewhere does not pass, so the migration needs a profile of its own. The rule is
checked before anything is posted, because the fix afterwards is to reverse every
customer or vendor voucher.

Nothing is journalized unless the whole batch passes. A partial load would leave a
difference that nobody can explain later.

## 5. Journals

Three general journals are **created, not posted**. A finance user reviews and posts
them, so loading the data and approving it can be kept with different people. Every
transaction date is the cutover date.

### Ledger journal

1. Take the `Valid` trial balance rows and find each row's target main account and
   department from its treatment.
2. Sum debit less credit for each target main account and department.
3. Leave out groups that sum to zero.
4. Write one line per group, ordered by main account and department: a debit when the
   sum is positive, otherwise a credit. Currency is the accounting currency.
5. All lines share one voucher.

### Customer and vendor journals

One line and one voucher per `Valid` open item, ordered by line number. The offset
account is the clearing account.

| | Positive amount | Negative amount |
|---|---|---|
| Customer | debit customer | credit customer |
| Vendor | credit vendor | debit vendor |

Each line keeps the original currency, invoice number, invoice date (as document
date) and due date, and uses the cutover rate and the batch's posting profile.

A journal that would have no lines is not created.

Opening lines carry no sales tax codes. The tax on an open invoice was reported in the old system.

### Why a clearing account

The control balances go to the clearing account from the ledger journal and come
back out through the customer and vendor journals, which post to the real control
accounts through the posting profile. The control accounts are therefore built only
from open items, and **the clearing account ends at zero only if subledger and
ledger agree**.

### Re-runs

Creating journals twice for a batch is refused. So is a journal name with a continuous voucher
sequence, which would block other users while thousands of vouchers are taken. So is creating them
while another batch with the same cutover date already has journals, because the opening balances would double.

If finance deletes all journals of a batch without posting them, the batch is freed the next time it
is validated, journalized or deleted, and can be corrected and run again. A journal that was ever posted keeps the batch tied
to it, even if the journal record is cleaned up later. Validation runs again in the same
transaction that creates the journals, so a row changed after validation cannot slip
through.

## 6. Reconciliation after posting

Reconciliation reads what D365 actually posted and compares it with what the source
rows say should be there. It compares amounts in accounting currency, with a debit
positive.

| Check | Compared per | Expected |
|---|---|---|
| `MainAccount` | main account and department | the ledger journal groups from section 5, except the clearing account |
| `Control` | main account | customer open items (debit) and vendor open items (credit), at the mapped control accounts |
| `Clearing` | clearing account | zero |
| `Customer` | customer | that customer's open items |
| `Vendor` | vendor | that vendor's open items, as a credit |

- The comparison works in both directions: something posted but not expected is a
  difference too.
- Control and clearing accounts are compared without department, because a customer
  or vendor can bring its own default dimensions.
- A batch is `Reconciled` only when every journal that was created is posted and
  every difference is exactly zero. Until then it keeps its status. If a batch that was
  `Reconciled` shows a difference or an unposted journal in a later run, it goes back to
  `JournalsCreated`.

## 7. Limits

**Not covered:** fixed assets, inventory on hand, open orders, bank reconciliation, tax history,
foreign-currency ledger balances, comparative periods, payments without an invoice number,
invoices with several due dates, and more than one legal entity per batch. Customers, vendors,
main accounts and departments must already exist.

**Accounts that another D365 module feeds,** such as inventory, fixed assets and bank, are loaded
here as ledger balances only. Loading those modules later would count them twice unless they get
a clearing account of their own.

**Year end only.** Closing revenue and expense into retained earnings is right because the cutover
is the fiscal year end. A cutover during the year must keep them. After posting, the standard
year-end close carries the balances into the new year.

**What reconciliation proves.** It proves that D365 holds what was loaded. It does not prove that the
extract was right. These would pass and need other checks, such as a comparison with the legacy
aged listings:

- one invoice missing and another too high by the same amount;
- an invoice on the wrong customer in the legacy extract;
- two invoices of one customer with swapped amounts;
- a wrong due date.

**Clearing** is compared in total. Customer or vendor default dimensions can leave offsetting amounts
per department on it.

**Separate duties** need role setup. The model offers separate privileges and records who created and
changed each batch, but D365 roles and journal approval decide who may do what.

**Partly posted.** If one journal of a batch is posted and another is deleted, the batch stays tied to
its journals and the missing entry must be made by hand.
