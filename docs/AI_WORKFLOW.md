# How AI was used to build this

I decided what to build, how unclear cases should be handled and when to stop and look. AI agents
(Claude) wrote most of the code and text. This page shows the process and what it found.

## The process

1. **Rules first.** Each example has one page of written rules. Everything is built from it.
2. **Two separate builds.** One agent wrote the X++ and another the Python, from the same page. Neither
   was shown the other's code.
3. **Tests that are tested.** A script makes one small change to the rule code at a time, from a list
   written by hand, and checks that a test notices. The list and the tests grew together.
4. **Separate reviews.** Each reviewer started fresh, got one job, and was not told what I or the
   builders thought of the work.
5. **Nothing is hidden.** A finding is fixed, or written down as a limit.

## What the process found

| Step | Found | Result |
|---|---|---|
| Building twice | The rules did not say what happens with two control accounts for customers | New batch rule `B07` |
| Building twice | An approved pay amount stayed valid after the hours changed | An approval now covers one exact case |
| Breaking rules | No test used one account as both customer and vendor | Test added |
| Blind solver | Worked out every result from the rules and data alone | All 224 lines, the ledger and pay journals and the party balances were the same ([compare](../reviews/blind_solver)) |
| Accounting review | The customer posting setup was only checked after posting | New batch rule `B08` |
| Accounting review | A second batch could load the opening balances twice | Refused |
| Accounting review | One person could load both the rates and the approved file | Separate privilege |
| X++ review | A batch was stuck for good if finance deleted its journals | The batch is freed, unless a journal was ever posted |
| X++ review | Pay journals could be edited by hand before posting | Protected like the opening journals |
| X++ review | An unknown department failed late with an unclear error | Clear error message |
| Check of the late fixes | Two batches started at the same moment could still load the balances twice | All batches for the date are locked first |
| Evidence review | All figures could be reproduced, but some wording claimed more than the tests show. The AI headline compared with the weaker text setting | Wording corrected, six missing rule changes added |

## What the reviews could not settle

- None of the reviewers could compile the X++. Their open questions are in
  [FIRST_BUILD.md](FIRST_BUILD.md).
- The builders and reviewers are AI models from the same family, so they may share blind spots. The
  blind solver and the Python agreeing shows that the rules are clear. It does not prove that the
  rules are right, and it says nothing about the X++, which has not run.

## AI inside the solution

That is a different question, with its own test: [AI_TEST.md](AI_TEST.md).
