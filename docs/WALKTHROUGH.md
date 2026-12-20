# Walkthrough: one vendor invoice

This page follows one invoice from the sample data through the X++. The amounts come from
the sample files and the Python run.

| Field | Value |
|---|---|
| Vendor | `V-2003`, Delmarva Precision Components LLC |
| Invoice | `DPC-2026-1187`, dated 5 November 2026, due 4 January 2027 |
| Amount | USD 18,875.00 |
| Legacy accounting amount | CAD 25,938.03 |
| Cutover rate | 1.3742 CAD per USD |

In the legacy trial balance this invoice is part of account `2000`, accounts payable, with
a credit balance of CAD 109,129.96.

## 1. Load

The file goes through Data management into `OBMOpenItem`. `insert()` locks the batch record
and refuses the row if the batch already has journals. Duplicate invoices are allowed in, so
that validation can report them instead of the import failing without a business reason.

## 2. Validate the row

`OBMOpenItemValidator` needs two passes. `register()` counts every invoice first, because a
duplicate is only visible once all rows are known. `validate()` then applies rules `I01` to
`I07`.

The rate check `I05` is worth a closer look: 18,875.00 x 1.3742 = 25,938.025, exactly half a
cent. Rounding half away from zero gives 25,938.03 and matches the legacy amount. Rounding
half to even would give 25,938.02 and wrongly reject the row.

The rule matters because the journal line carries only the USD amount and the rate. D365
works out the CAD amount itself. If that differed from the legacy amount, the clearing
account could never reach zero.

## 3. Check the batch

`OBMBatchValidator` adds up all vendor items and compares them with account `2000`. Both are
CAD 109,129.96, so gate `B04` stays quiet. One cent of difference would stop the whole batch.

## 4. Create the journals

`OBMJournalService` locks the batch, validates everything again in the same transaction, and
calls `OBMJournalCreator`. This invoice is affected by two journals:

| Journal | Line | Debit CAD | Credit CAD |
|---|---|---|---|
| Ledger | clearing `999000`, vendor part of the control balances | | 109,129.96 |
| Vendor | `V-2003`, through the posting profile to `200000` | | 25,938.03 |
| Vendor | offset `999000` | 25,938.03 | |

In the real ledger journal, the customer and vendor parts of the clearing account are one
line: 232,155.75 less 109,129.96 is a debit of 123,025.79.

`ExchRate` is stored as 137.42, because D365 expresses journal rates per 100 units of the
currency. `TransDate` is the cutover date, and the original invoice date goes into
`DocumentDate`.

Account `200000` is never written to directly. Only vendor lines can build it.

## 5. Post

A finance user reviews and posts the three journals in standard D365. Until then,
`OBMLedgerJournalTrans_Extension` refuses changes to the amounts, accounts and rates on these
lines.

## 6. Reconcile

`OBMPostedBalances` reads what D365 posted, and `OBMReconciler` compares it with the source
rows:

| Check | Expected | Posted (Python simulation) | Difference |
|---|---|---|---|
| Control `200000` | -109,129.96 | -109,129.96 | 0.00 |
| Clearing `999000` | 0.00 | 0.00 | 0.00 |

The vendor check does the same for `V-2003` alone. It exists because an invoice posted to
the wrong vendor leaves every ledger total correct. Only a comparison per vendor finds it.

# Walkthrough: one pay line that stops

Employee `E-1028` from the sample run with planted problems: raw title `Whse Worker`, level `LEAD`,
department `SERVICE`, 88 hours. The approved file says 2,006.40.

1. **Title.** `PRLTitleRoles` looks the title up in the approved map and finds the role `HANDLER`.
2. **Rules.** `PRLRuleMatcher` finds two rules that each fill one field: `R21` for the department
   `SERVICE` and `R26` for the level `LEAD`. Neither is more specific.
3. **Result.** `PRLLineCalculator` gives the line code `P04` and no amount. Choosing one of the two
   rules would be a guess, even though one of them might match the approved file.
4. **A person.** A reviewer who did not create the run approves 2,006.40 once and writes why.
   `PRLDecisionPolicy` checks that this is allowed, and the decision stores the exact case.
5. **If something changes.** If the hours, title, level or department change later, the decision
   lapses on the next calculation and the line waits again.
6. **Lasting fix.** The better answer is to add a rule for `HANDLER`, `LEAD` and `SERVICE` together.
   It fills both fields, so it wins, and the line calculates by itself next time.
