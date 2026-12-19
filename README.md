# Business rules to X++ for Dynamics 365 F&O

Two worked examples of turning written business rules into X++ for Dynamics 365 Finance &
Operations, each with a check that proves the result.

1. **Opening balances:** move a trial balance and open invoices into D365 and reconcile what was
   posted against the old system.
2. **Pay rules:** turn an approved pay spreadsheet into rules by role, level and department. Any
   unclear case stops and waits for a person.

> **Status: the X++ has not been compiled or run in D365.** I built this as a personal
> project to learn X++ and have no D365 developer environment. What does run is a
> separate Python implementation of the same rules, and it produced every result below.
> The X++ is checked for structure and for references to real D365 fields, which is
> not the same as compiling it. All people, companies and amounts are synthetic.

**See it work:** open [docs/index.html](docs/index.html) in a browser. Choose a mistake and watch
which check finds it, or open a pay line to see how its amount was reached.

## Example 1: opening balances

At go-live the ledger, customer balances and vendor balances must agree with the old system to
the cent. The hard mistakes are the ones that leave the totals correct.

```
CSV files > Data management > validate rows and batch > 3 unposted journals
          > finance reviews and posts > reconcile posted against source, line by line
```

- 13 row rules and 8 batch rules, each with a code, so every rejected row says why.
- One bad row stops the whole batch.
- A clearing account ends at zero only if the ledger and the invoices agree.
- Reconciliation goes down to each customer and vendor, and looks for what is missing and for what
  nobody expected.

## Example 2: pay rules

```
raw title > approved role > most specific rule > hours x rate > compare with approved file
                                              \ unclear: wait for a person
```

- Exactly one rule applies, or the line waits. A gap, a tie or a rate change inside the period is
  never guessed.
- A person can approve an amount once, with a reason. If anything about the case changes later, the
  approval no longer counts.
- The person who created the run cannot approve its exceptions.
- No pay journal is created while a line is open.

## Where AI helps, and where it does not

Old systems hold titles such as `Sr Acctg Clk - A/P`. AI suggests which standard role is meant, and
a person approves it. AI never sees names or pay, never sets an amount, and everything works
without it.

I tested it on 142 job titles with official answers from Statistics Canada:

| Method | Right role | Wrong role | Still need a person |
|---|---|---|---|
| Text matching, best setting | 58 | 56 | 84 |
| Text matching, cautious setting | 14 | 7 | 128 |
| AI, three runs | 64 to 68 | 7 or 8 | 74 to 78 |

The gain is far fewer wrong suggestions. About half of the titles still need a person. The plan,
which was written before the test, and all results are in [docs/AI_TEST.md](docs/AI_TEST.md).

## Measured results

These come from the Python reference on synthetic data. [docs/impact.json](docs/impact.json) holds
every figure with the command that reproduces it.

| What was tested | Opening balances | Pay rules |
|---|---|---|
| Size of the large run | 5,200 rows | 2,006 people |
| Planted data errors caught | 108 of 108 | 114 of 114 |
| False alarms | 0 | 0 |
| Mistakes made after the journals were created, found | 10 of 10 | 5 of 5 |
| Difference left on correct data | 0.00 | 0.00 |
| Rules broken on purpose, noticed by a test | 47 of 47 | 28 of 28 |

## Where to look in the X++

The D365 source is the XML under `Metadata/`. The folder `xpp/` holds the same code as
plain text, which is easier to read here.

| To see | Open |
|---|---|
| Business rules as code | [OBMOpenItemValidator](xpp/OBMOpenItemValidator.xpp), [PRLLineCalculator](xpp/PRLLineCalculator.xpp) |
| Finding the one rule that applies | [PRLRuleMatcher](xpp/PRLRuleMatcher.xpp) |
| A date-effective table | [PRLPayRule](xpp/PRLPayRule.xpp) |
| General journals with financial dimensions | [OBMJournalCreator](xpp/OBMJournalCreator.xpp), [OBMDimensionBuilder](xpp/OBMDimensionBuilder.xpp) |
| Posted GL, customer and vendor balances | [OBMPostedBalances](xpp/OBMPostedBalances.xpp), [OBMReconciler](xpp/OBMReconciler.xpp) |
| Human approval | [PRLDecisionPolicy](xpp/PRLDecisionPolicy.xpp), [PRLDecisionService](xpp/PRLDecisionService.xpp) |
| Batch jobs with SysOperation | [PRLJournalService](xpp/PRLJournalService.xpp), [OBMBatchController](xpp/OBMBatchController.xpp) |
| Chain of Command | [OBMLedgerJournalTrans_Extension](xpp/OBMLedgerJournalTrans_Extension.xpp) |
| Unit tests | [PRLLineCalculatorTest](xpp/PRLLineCalculatorTest.xpp), [OBMSampleScenarioTest](xpp/OBMSampleScenarioTest.xpp) |

The rules are in [docs/RULES.md](docs/RULES.md) and [docs/PAY_RULES.md](docs/PAY_RULES.md), the
objects in [docs/DESIGN.md](docs/DESIGN.md). [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md) follows one
vendor invoice and one pay line through the code.

## How the two versions check each other

The X++ and the Python were written from the same rules pages, each without sight of the other. A
script then turns the sample data and the Python results into X++ test classes. Once the X++ can
run, its end-to-end tests have to reach the same codes, amounts and journal lines.

## Run the checks

You need [uv](https://docs.astral.sh/uv/). No D365 is required.

```
uv run pytest                                # every rule, journal and reconciliation
uv run python tools/check_model.py           # static checks on the X++ models
uv run python tools/mutation_check.py        # break each rule, confirm a test fails
uv run python tools/impact_report.py         # measure everything again
uv run python ai_test/score.py               # score the recorded AI answers
```

## Try the X++

With a D365 development environment: copy the folders in `Metadata/` to the metadata folder, open
the solutions in `Projects/`, build, and synchronize the database. Expect to fix compile errors on
the first build. [docs/FIRST_BUILD.md](docs/FIRST_BUILD.md) lists what to check first.

## Known limits

- Standard posting is only imitated in Python. Real posting also involves tax, workflow and
  account structures.
- There are no forms. Data loads through Data management, and the operations are menu items.
- Opening balances: one legal entity per batch, ledger balances in accounting currency only, no
  fixed assets or inventory.
- Pay rules: gross pay from hours and a rate. No tax, deductions, overtime or payroll law.
- The AI test used public job titles that a model may have seen before. Time saved was not measured.

## Built with AI assistance

I used AI agents to write and review the code. The rules were written first, two versions were built
separately, and four independent reviews followed. [docs/AI_WORKFLOW.md](docs/AI_WORKFLOW.md) shows
what the reviews found and what changed.

## Credits

- Standard table field names: Microsoft [Common Data Model](https://github.com/microsoft/CDM), CC BY 4.0.
- Job titles: adapted from Statistics Canada, National Occupational Classification (NOC) 2021
  Version 1.0, accessed 19 December 2026, under the
  [Statistics Canada Open Licence](https://www.statcan.gc.ca/en/reference/licence). This does not
  constitute an endorsement by Statistics Canada of this product.

Everything else is under the [MIT licence](LICENSE).
