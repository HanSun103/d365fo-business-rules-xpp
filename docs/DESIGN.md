# Design

This describes X++ that has not been compiled yet. See [FIRST_BUILD.md](FIRST_BUILD.md).

Read [RULES.md](RULES.md) first. This page says how the rules become X++ objects.

## Flow

```
 CSV files -> Data management (DMF) -> staging -> data entities -> OBM tables
                                                                     |
                        OBMValidateService  (batch)   rows and gates |
                                                                     v
                        OBMJournalService   (batch)   3 unposted general journals
                                                                     |
                              finance user reviews and posts in standard D365
                                                                     v
                        OBMReconService     (batch)   posted vs expected, line by line
```

## Objects

Product model: `OpeningBalanceMigration`. Test model: `OpeningBalanceMigrationTest`.
Prefix: `OBM`.

| Kind | Objects |
|---|---|
| Enums | `OBMTreatment`, `OBMPartyType`, `OBMRowStatus`, `OBMBatchStatus`, `OBMReconCheck` |
| Tables | `OBMBatch` (settings, status, journal numbers), `OBMAccountMap`, `OBMCutoverRate`, `OBMTrialBalance`, `OBMOpenItem`, `OBMReconLine` |
| Data entities | `OBMBatchEntity`, `OBMAccountMapEntity`, `OBMCutoverRateEntity`, `OBMTrialBalanceEntity`, `OBMOpenItemEntity`, each with a DMF staging table |
| Rule classes | `OBMAmount`, `OBMTargetLookup`, `OBMTrialBalanceValidator`, `OBMOpenItemValidator`, `OBMBatchValidator`, `OBMLedgerLineBuilder` |
| Posting classes | `OBMJournalCreator`, `OBMDimensionBuilder` |
| Reconciliation | `OBMExpectedBalances`, `OBMPostedBalances`, `OBMReconciler` |
| Operations | a SysOperation contract, controller and service for validate, create journals and reconcile |
| Extension | Chain of Command on `LedgerJournalTrans`, so journal lines created by a migration batch cannot be edited by hand |
| Security | one privilege to load and validate, one to create journals, one to reconcile |
| Tests | in the test model: `SysTestCase` classes per rule class, plus an end-to-end test of both sample scenarios up to the ledger journal lines |

## Decisions

1. **Rules are separate from D365 lookups.** `OBMTargetLookup` is the only rule class
   that touches standard master data. Tests replace it with a stub, so the rules can
   be tested without a configured company.
2. **Journals are created, not posted.** This keeps the approval step with finance and
   uses standard posting.
3. **All or nothing.** Journals are created in one transaction. The batch record is
   locked first, so two users cannot create them twice.
4. **No tolerance.** Amounts are compared at two decimals. A difference is shown, never
   absorbed.
5. **Standard objects are extended, never changed.**

# Pay rules

Read [PAY_RULES.md](PAY_RULES.md) first. Product model: `PayRules`. Test model: `PayRulesTest`.
Prefix: `PRL`. It uses the rounding, key, dimension and reconciliation classes of the first model.

```
 CSV files -> Data management (DMF) -> staging -> data entities -> PRL tables
                                                                     |
                        PRLCalculateService (batch)   one rule, or an open line
                                                                     |
                        PRLDecisionService            a person approves, or accepts a title
                                                                     |
                        PRLJournalService   (batch)   calculates again, 1 unposted journal
                                                                     |
                              finance user reviews and posts in standard D365
                                                                     v
                        PRLReconService     (batch)   posted vs expected per department
```

| Kind | Objects |
|---|---|
| Tables | `PRLRun`, `PRLTitleMap`, `PRLPayRule` (date effective), `PRLPayLine`, `PRLApprovedPay`, `PRLDecision`, `PRLTitleSuggestion`, `PRLReconLine` |
| Data entities | run, title map, pay rules, employees, approved pay and title suggestions |
| Rule classes | `PRLTitleRoles`, `PRLRuleMatcher`, `PRLLineCalculator`, `PRLDecisionPolicy`, `PRLJournalLineBuilder` |
| Operations | calculate, create journal and reconcile in batch; approve a line, accept or reject a suggestion by hand |
| Security | one privilege each to load and calculate, to load the approved file, to decide, to create the journal and to reconcile |

Decisions:

1. **Ties are not broken by a hidden priority.** If level and department both fit, the code does
   not choose. The business must say which matters more.
2. **A decision belongs to one exact case.** It stores everything the person saw. If any of it
   changes, the decision lapses.
3. **Rules are dated, never overwritten.** A new rate is a new rule with a start date, so old runs
   can still be explained.
4. **AI stays outside D365.** Suggestions are imported as data. The model calls no AI service.
