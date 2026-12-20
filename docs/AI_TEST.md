# Does AI help with unclear job titles?

The plan below was written before the first scored AI run, and the results were added afterwards. The
repository was published in one step, so its history cannot show that order.

## The job

Old HR systems are full of titles such as `Sr Acctg Clk - A/P`. Someone has to decide which
standard role each one means before a pay rule can apply (code `P01` in
[PAY_RULES.md](PAY_RULES.md)). The question is whether AI suggestions reduce that work, and
what their mistakes would cost.

## Where the right answers come from

Not from AI. Statistics Canada's National Occupational Classification (NOC 2021 V1.0) lists
real job titles under the occupation each belongs to.

- The standard roles are a fixed set of NOC unit groups that fit a distributor.
- Every method knows each role's name and NOC's *illustrative examples* for it.
- The test titles come from NOC's longer list, *All examples*, without the illustrative ones.
- A script with a fixed random seed picks the titles and roughens them the way old systems
  do: abbreviations, capitals, levels and employment tags such as `(PT)`. No one picks titles by hand.

## The cases

| Kind | Right answer |
|---|---|
| A title from one of the standard roles | that role |
| A title from an occupation the company does not have, half of them from nearby occupations | no suggestion |
| One generic word shared by several roles, such as `Supervisor` | no suggestion |

A small development set is used to write the prompt and tune the text matching. The test set is
separate and is not looked at while doing so.

## The methods

1. **Exact match** with the known titles.
2. **Text matching:** closest known title by spelling, with a threshold below which it gives no
   suggestion. It gets the very list of abbreviations that was used to roughen the titles,
   which is more help than it would have in real life. Two thresholds are set on the
   development set: *best* gives the most right answers, counting correct silence, and *cautious* is the lowest one that
   makes no wrong suggestion there. On that small set it makes no suggestion at all.
3. **AI:** a language model with the same role list and examples. It may answer "none".

## What is counted

| Result | Meaning for the reviewer |
|---|---|
| Right role | approve |
| Right to stay silent | research, as it should be |
| Silent although a role exists | research |
| Wrong role | the reviewer must notice it and then research |

- **Research needed** = silent cases + wrong suggestions.
- Every role has its own base rate, so **every wrong suggestion would change someone's pay** if
  a person approved it.
- The AI is run three times. All runs are reported, not the best one.
- Cost is the list price of the tokens used.

## Known limits

- The 12 generic words are words that several roles share, so matching by spelling is bound to
  struggle with them.
- NOC is public, so a model may have seen it in training. Company-specific titles could be
  harder.
- The roughening is done by a script. Real data is messier in ways a script does not imitate.
- The test does not measure time saved. That needs a person with a stopwatch.

## Results

142 test cases: 130 roughened NOC titles and 12 generic words. 106 have a right role and 36 do not. Scored once, after the plan, prompt and
thresholds were fixed. Reproduce with `uv run python ai_test/score.py`; the model's recorded
answers are in [data/titles/runs](../data/titles/runs).

| Method | Right role | Wrong role | Silent | Research needed |
|---|---|---|---|---|
| Exact match | 0 | 0 | 142 | 142 |
| Text matching, best | 58 | 56 | 28 | 84 |
| Text matching, cautious | 14 | 7 | 121 | 128 |
| AI, run 1 | 68 | 7 | 67 | 74 |
| AI, run 2 | 66 | 8 | 68 | 76 |
| AI, run 3 | 64 | 8 | 70 | 78 |

Exact match finds nothing by design: titles the company already knows were left out of the test.

**What AI is good for here.** With about the same number of mistakes (7 or 8), AI settles 64 to 68
titles and text matching settles 14. No threshold brings text matching near AI on both counts: its
most right answers are 62, with 79 wrong ones. When AI names a role, it is right about 9 times in 10.
Text matching is right about half the time at its best setting and two times in three at its cautious
one.

**What it does not do.** It does not remove the work. About half of the titles still need a person
to look them up. Compared with text matching at its best setting, that is only 6 to 10 fewer. That
setting also makes 56 wrong suggestions, which someone would have to catch.

**Its mistakes are believable ones.** It matched `INVOICE CONTROL CLK` to accounting clerks,
while NOC lists it under inventory control. That is why a person approves every suggestion.

It gave no role to any of the 36 titles that have none, in all three runs. The three runs gave
the same answer for 127 of 142 titles.

Model: Claude Opus 5.5 at low effort. One run took about 2 minutes and cost $0.25 to $0.35 at
list price, or $0.18 to $0.25 per 100 titles.
