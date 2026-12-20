# Can AI learn pay rules from past lines?

Many companies have years of pay data and no written pay policy. The rules are in the heads of a few
experienced people. This test asks what AI can do with the data alone, and what changes once those
people write the rules down.

## The case

Northlake Instruments is invented, and so are its people and pay lines. A line has a role, a title level, the rate on
file, the hours per day and a supervisor's note in free text. Pay depends on overtime, acting pay for covering a
higher role, call-ins, night, Sunday and trainer premiums, and moves between roles.

AI reads the note and proposes hours and rates, or sends the line to a person with a question. A program does the
arithmetic. Payroll reviews.

| Version | What AI got |
|---|---|
| A | past lines with the total that was paid |
| B | the same lines as a payroll register: earning code, hours, amount |
| C | the same as A, plus the [written pay policy](../policy_test/skill/northlake-hourly-pay/SKILL.md) |

All versions had the same instructions. They say that past lines can contain mistakes, and that asking a person is the
right answer when nothing shows how a case is paid.

## Results

A run passes only if every line is right to the cent, or is rightly sent to a person. For A and B, asking also counts as
right on lines that the past does not settle. Every run is shown in [policy_results.json](policy_results.json).

### Messy past lines: 41 sealed lines, five runs per version

"Sealed" means kept back until the final runs.

The 87 past lines include 9 that were paid wrongly, and three rules changed in November 2026.

| | Runs all right | Lines right | Asked fairly | Wrong amount | Should have asked, but paid | Asked needlessly | Wrong pay per run |
|---|---|---|---|---|---|---|---|
| A, past lines | 0 of 5 | 23 to 27 | 6 to 13 | 2 to 8 | 1 or 2 | 1 | 34.80 to 271.99 |
| B, register | 0 of 5 | 27 to 30 | 2 to 4 | 5 to 9 | 1 or 2 | 0 or 1 | 219.99 to 295.19 |
| C, written policy | 5 of 5 | 41 | 0 | 0 | 0 | 0 | 0.00 |

Where A and B went wrong, ten runs together:

| Lines | Answers | Right | Asked | Paid wrongly |
|---|---|---|---|---|
| 17 that the past lines settle | 170 | 159 | 9 | 2 |
| 11 whose rule also has a wrongly paid past line | 110 | 100 | 5 | 5 |
| 1 on a rule that changed | 10 | 0 | 1 | 9 |
| 12 that the past lines never show | 120 | 9 | 53 | 58 |

- 24 of the 41 lines were built so that the past does not clearly settle them.
- **Cases that had never come up caused most of the mistakes.** AI asked about fewer than half of them and paid the others, mostly wrongly.
- **The changed rule made it worse.** Acting pay now starts at three shifts in a row, but most past lines show five. This
  was behind 30 of the 62 wrong amounts, 21 of them in combinations that the past never shows.
- All ten runs paid a week with a public holiday as a normal week.
- Wrongly paid past lines rarely misled AI.
- The register gave more right lines than plain totals, but also more wrong payments and fewer questions.

### Clean past lines: 37 sealed lines, simpler rules

With 110 past lines that contain no mistakes and no rule changes, version A passed 5 of 5 runs with no policy at all.
B and C were not run on this set.

### The first messy round, and why it was replaced

In the first round (36 lines) C also passed 5 of 5, and A and B passed 0 of 5. A review then found that the policy text
used some of the same wording as the test notes and listed exactly the mistakes that were planted, and that the
instructions pushed AI to guess. The policy was rewritten and new lines were made. The old policy is kept in
`policy_test/round1`, and the runs are in `data/policy_messy/runs`.

## How the test was kept fair

1. The notes were written by separate AI writers who saw the facts of each line, but not the policy or the pay.
2. An AI reviewer solved the practice lines from the policy alone and matched the key. Its findings were fixed. One of
   them made the test easier for A and B: there were too many wrong past lines to be believable.
3. Policy, instructions and past lines were frozen after one practice run per version.
4. Another AI reader solved all 41 sealed lines from the policy alone and matched the key on each ([answers](../data/policy_hard/reader_answers.json)). An earlier reader had
   pointed out two unclear sealed lines, which were corrected before any run. The policy did not change.
5. Before any sealed run, two readers marked which lines the past can settle, one for A and one for B. Asking counts as
   right on those they left open and on lines whose rule is contradicted or not shown.
6. `policy_test/messy/check_rules.py` breaks 21 rules one at a time. Each break changes at least one sealed line.
7. `policy_test/check_scorer.py` gives the scorer made-up answers, such as "ask on every line". Only the perfect one passes.

## What this does not show

- It is one invented company and one model, Claude Opus 5.5 at medium effort, without tools. The policy was given as text.
- The case was designed so that the past lines are not enough. It does not show how often that happens in real companies.
- Five runs on the same lines show how steady the answers are. They are not 205 different cases.
- The cases and the policy have the same author. A company's real policy would have gaps of its own.
- One line can be disputed. A and B asked in 9 of 10 runs whether a protected old rate follows a later raise. The
  policy settles that, the past lines do not, and the scoring counted it as asked needlessly. No pass depends on it.
- The policy simplifies Ontario's rules and is not advice on pay. One company rule, that premiums are not multiplied
  by overtime, would need a legal check.
- The steps with separate AI writers and reviewers are described here, but only the reader's answers and the marked lines
  are stored.
- It was not measured how long it takes people to write such a policy, or how much time AI saves.

## Run it

```
uv run python policy_test/score.py sealed hard -v        # score the recorded runs, line by line
uv run python policy_test/messy/check_rules.py           # break each rule
uv run python policy_test/check_scorer.py hard           # test the scorer
uv run python policy_test/run.py C sealed 6 hard         # a new run; needs a signed-in command line tool
```

In the second messy round, a run took 64 to 187 seconds and $0.17 to $0.56 at list price.
