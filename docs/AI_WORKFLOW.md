# How AI was used to build this

I decided what to build, how unclear cases should be handled and when to stop and look. AI agents
(Claude) wrote most of the code and text. This page shows the process and what it found.

## The process

1. **Rules first.** Each example has one page of written rules. Everything is built from it.
2. **Two separate builds.** One agent wrote the X++ and another the Python, from the same page. Neither
   was shown the other's code.
3. **Tests that are tested.** A script breaks one rule at a time and checks that a test notices.
4. **Four separate reviews.** Each reviewer started fresh, got one job, and was not told what I or the
   builders thought of the work.
5. **Nothing is hidden.** A finding is fixed, or written down as a limit.

## What the process found

| Step | Found | Result |
|---|---|---|
| Building twice | The rules did not say what happens with two control accounts for customers | New batch rule `B07` |
| Building twice | An approved pay amount stayed valid after the hours changed | An approval now covers one exact case |
| Breaking rules | No test used one account as both customer and vendor | Test added |
| Blind solver | Worked out every result from the rules and data alone | All 224 rows and pay lines, the ledger and pay journals and the party balances were the same |
| Accounting review | The customer posting setup was only checked after posting | New batch rule `B08` |
| Accounting review | A second batch could load the opening balances twice | Refused |
| Accounting review | One person could load both the rates and the approved file | Separate privilege |
| X++ review | A batch was stuck for good if finance deleted its journals | The batch is freed, unless a journal was ever posted |
| X++ review | Pay journals could be edited by hand before posting | Protected like the opening journals |
| X++ review | An unknown department failed late with an unclear error | Clear error message |
| Evidence review | <!-- evidence --> | <!-- evidence result --> |

## What the reviews could not settle

- None of the reviewers could compile the X++. Their open questions are in
  [FIRST_BUILD.md](FIRST_BUILD.md).
- The builders and reviewers are AI models from the same family, so they may share blind spots. The
  two versions agreeing shows that the rules are clear. It does not prove that the rules are right.

## AI inside the solution

That is a different question, with its own test: [AI_TEST.md](AI_TEST.md).
