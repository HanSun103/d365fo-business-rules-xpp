# Business rules to X++ for Dynamics 365 F&O

Business rules for opening balances and pay, turned into X++, with a check that shows whether the result
is right. Anything unclear goes to a person.

**[Open the live results page](https://hansun103.github.io/d365fo-business-rules-xpp/)** · [How it works](#how-it-works) · [Gallery](#gallery) · [Technology](#technology) · [Limits](#known-limits)

> **Status: the X++ has not been compiled or run in D365.** This is a personal project to learn X++, with AI agents
> writing most of the code and text. I have no D365 developer environment. A separate Python version of the same rules
> does run and produced the results below. The AI results come from recorded runs. All people, companies and amounts
> are invented.

[![Python tests and static checks](https://github.com/HanSun103/d365fo-business-rules-xpp/actions/workflows/checks.yml/badge.svg)](https://github.com/HanSun103/d365fo-business-rules-xpp/actions/workflows/checks.yml) Python tests and static checks, not a D365 build.

## Objective

When a company moves to a new ERP, two things are easy to get wrong:

| Problem | What this project does |
|---|---|
| The totals match, but an invoice sits on the wrong customer | Compares every account, customer and vendor with the data taken from the old system, to the cent |
| Pay rules are spread over spreadsheets, job titles and people's heads | Turns them into written rules, applies exactly one to each line, and stops when none or two fit |

## Mission

**Let software and AI take the routine work. Keep the decisions with the people who know the business.**

- No guessing: an unclear line waits for a person.
- No hidden differences: there is no tolerance, and every difference is shown.
- AI only suggests. It never approves and never posts.

## Impact

| Question | Test | Result |
|---|---|---|
| Are bad rows stopped? | 5,200 opening balance rows and 2,006 pay lines with planted errors | 222 of 222 expected findings, 0 false alarms |
| Are mistakes found after the journals exist? | 15 planted mistakes (10 in balances, 5 in pay), in simulated posting | 15 of 15 found |
| Would a wrong rule be noticed? | 83 small changes to the rule code, one at a time | 83 of 83 noticed by a test |
| Can AI sort out old job titles? | 142 titles, compared with matching by spelling. Both had 7 or 8 wrong | AI named the right role for 64 to 68, spelling for 14 |
| Can AI work out pay from messy past lines? | 41 new lines, five runs | 0 of 5 runs all right |
| And when it also gets the written rules? | The same 41 lines, five runs | **5 of 5 runs all right** |

**What this could mean in a real project:** mistakes show up before go-live instead of after it, and people spend their
time on the few lines that need a decision. That is the aim, not a measured result.

The errors were designed for these tests, so this is not a detection rate for real data. Time and money saved were not
measured. The two pay tests with AI use a separate, harder set of pay rules than Example 2 below.

Every figure can be recalculated from the files here: [impact.json](docs/impact.json), [title test](docs/AI_TEST.md),
[pay test](docs/POLICY_TEST.md).

## How it works

```mermaid
flowchart TD
    A["Data from the old system"] --> B{{"Do the rules clearly apply?"}}
    B -- "No" --> P["A person corrects or decides"]
    P --> B
    AI["AI suggests what an old job title means"] -.-> P
    B -- "Yes" --> J["Create journals, not posted yet"]
    J --> F["Finance reviews and posts"]
    F --> R{{"Does every balance match?"}}
    R -- "Yes" --> D["Reconciled"]
    R -- "No" --> X["Show where it differs and by how much. A person investigates"]
    style P stroke-width:4px
    style F stroke-width:4px
    style X stroke-width:4px
```

The thick boxes are steps that need a person.

| | Example 1: opening balances | Example 2: pay rules |
|---|---|---|
| Input | Trial balance and open invoices | Job titles, hours, rates and an approved pay file |
| Main rule | One bad row stops the whole batch | The most specific rule applies, or the line waits |
| Control | A clearing account must end at zero | The person who created the run cannot approve its exceptions |
| Final check | Posted balances against the data taken from the old system | Posted pay against the expected amounts, by account and department |
| Full rules | [RULES.md](docs/RULES.md) | [PAY_RULES.md](docs/PAY_RULES.md) |

[WALKTHROUGH.md](docs/WALKTHROUGH.md) follows one vendor invoice and one pay line from start to end.

## Gallery

Click a picture to open the live page.

| Find the hidden mistake | See why a pay line waits |
|---|---|
| [![Five checks. Only the check of each customer shows a difference.](docs/images/opening-balances.png)](https://hansun103.github.io/d365fo-business-rules-xpp/) | [![A pay line that waits because two rules fit equally well.](docs/images/pay-lines.png)](https://hansun103.github.io/d365fo-business-rules-xpp/) |
| All totals match, but two customers are wrong. | Two rules fit equally well, so nobody guesses. |

| AI and old job titles | AI and weekly pay |
|---|---|
| [![Bars for two text matching settings and three AI runs.](docs/images/job-titles.png)](https://hansun103.github.io/d365fo-business-rules-xpp/#aititle) | [![Bars for past lines, earning codes and written rules.](docs/images/pay-test.png)](https://hansun103.github.io/d365fo-business-rules-xpp/#policy) |
| With about the same number of wrong answers, AI names the right role more often. | With the rules written down, every line was right. |

## Where AI helps, and where it needs people

| Task | What worked | Where people were needed |
|---|---|---|
| [Old job titles](docs/AI_TEST.md) | The right role for 64 to 68 of 142 titles | 74 to 78 titles, about half of them |
| [Pay from clean past lines](docs/POLICY_TEST.md#clean-past-lines-37-sealed-lines-simpler-rules) | 5 of 5 runs all right, with no written rules | Review |
| [Pay from messy past lines](docs/POLICY_TEST.md#messy-past-lines-41-sealed-lines-five-runs-per-version) | Right in 159 of 170 answers on weeks like the past ones | New cases and changed rules |

In the messy case, most wrong payments came from cases that the past lines never showed. I designed that case so that
the past lines are not enough. What was missing is what experienced people know. Once it was written down, AI could
apply it.

## Technology

| Area | Used here | Details |
|---|---|---|
| X++ | Date-effective tables, batch jobs with SysOperation, Chain of Command, unit tests | [Design](docs/DESIGN.md), [code as text](xpp/) |
| D365 Finance | General journals, financial dimensions, customer and vendor balances, clearing account | [Journals](docs/RULES.md#5-journals), [reconciliation](docs/RULES.md#6-reconciliation-after-posting) |
| Data migration | Data management with staging tables, row and batch checks, reconciliation | [Inputs](docs/RULES.md#2-inputs), [checks](docs/RULES.md#3-row-validation) |
| Human approval | Reasons, separate duties, approvals that end when the case changes | [A person decides](docs/PAY_RULES.md#5-a-person-decides) |
| Python | The same rules written separately, planted errors, rule changes that a test must notice | [reference](reference/), [tools](tools/) |
| AI | Fixed answer format, cases kept back until the end, every run recorded | [Title test](docs/AI_TEST.md), [pay test](docs/POLICY_TEST.md) |
| Power BI | Data files, DAX measures and a page plan. The report itself is not built yet | [powerbi](powerbi/README.md) |
| GitHub Actions | Tests and consistency checks on every push | [checks.yml](.github/workflows/checks.yml) |

<details>
<summary><b>Where to look in the X++</b></summary>

The D365 source is the XML under `Metadata/`. The folder `xpp/` holds the same code as plain text.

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

The code reads or writes these standard tables: `LedgerJournalTable`, `LedgerJournalTrans`, `LedgerJournalName`,
`GeneralJournalEntry`, `GeneralJournalAccountEntry`, `CustTrans`, `VendTrans`, `MainAccount` and the dimension tables. Field
names were checked against Microsoft's Common Data Model. It was not written for, or tested on, one D365 version.

</details>

## How the result is checked

1. The X++ and the Python were written from the same rules pages, each without sight of the other.
2. A separate agent worked out the sample results from the rules pages alone. All 224 lines match the Python
   ([blind solver](reviews/blind_solver)).
3. The sample data and the Python results are turned into X++ test classes. Once the X++ can run, its tests must reach
   the same codes, amounts and journal lines.

## Run it yourself

You need [uv](https://docs.astral.sh/uv/). No D365 is required.

```
uv run pytest                                # every rule, journal and reconciliation
uv run python tools/check_model.py           # static checks on the X++ models
uv run python tools/mutation_check.py        # change the rule code, confirm a test fails
uv run python reviews/blind_solver/compare.py   # compare with the blind solver
uv run python tools/impact_report.py         # measure everything again
uv run python ai_test/score.py               # score the recorded AI answers
uv run python policy_test/score.py sealed hard   # score the recorded pay answers
```

### Try the X++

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
- The AI test on titles used public job titles that a model may have seen before.
- The pay test uses one invented company and one AI model, named on the [test page](docs/POLICY_TEST.md). It is separate from the X++ pay rules.

## Built with AI assistance

I decided what to build, how unclear cases are handled and what to show. AI agents wrote most of the code and text.
The rules came first, two versions were built separately, and separate AI reviewers checked the result.
[AI_WORKFLOW.md](docs/AI_WORKFLOW.md) shows what the reviews found and what changed.

## Credits

- Standard table field names: Microsoft [Common Data Model](https://github.com/microsoft/CDM), CC BY 4.0.
- Job titles: adapted from Statistics Canada, National Occupational Classification (NOC) 2021
  Version 1.0, accessed 19 December 2026, under the
  [Statistics Canada Open Licence](https://www.statcan.gc.ca/en/terms-conditions/open-licence). This
  does not constitute an endorsement by Statistics Canada of this product. Titles shown unchanged are
  reproduced and distributed on an "as is" basis with the permission of Statistics Canada.

Everything else is under the [MIT licence](LICENSE).
