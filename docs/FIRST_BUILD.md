# First build in D365

The X++ has never been compiled. These are the points that static checks and reviews could not
settle, in the order to check them.

## When compiling and synchronizing

1. `PRLPayRule` is a date-effective table with a second unique index on the rule code alone. If the
   compiler or the synchronization refuses it, make that index non-unique and check it in code.
2. `PRLPayRuleEntity` reads a date-effective table without being date effective itself.
3. The staging tables were written by hand. If Data management does not accept them, regenerate them
   from the entities in Visual Studio.
4. The list of referenced modules in the model descriptors may be too short or too long.

## When creating and posting a journal

Use one customer, one vendor, one foreign-currency item and one ledger line first.

5. The lines set their fields directly and do not use `LedgerJournalEngine`. Check what standard
   defaults are missing, such as payment terms and the reporting currency rate.
6. The extension on `LedgerJournalTrans.update` refuses changed amounts, accounts and rates. Make sure
   that standard posting does not change them.
7. `OBMPostedBalances` finds ledger entries through `LedgerEntryJournal`, and customer and vendor
   transactions through the voucher and date of the journal lines. Check that both return rows, and
   that the journal lines are still there after posting.

8. A batch recognizes its journals by journal number. Check that the journal number sequence does not
   reuse the number of a deleted journal.

## With thousands of rows

9. Measure how long the batch lock and the voucher number sequence are held.

## Missing for daily use

There are no forms, menus, duties or roles. Approvals are entered in a dialog by run, line and
employee, which is easy to mistype. A real project would start with a form for the review queue.
