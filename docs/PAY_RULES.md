# Pay rules

The single source of truth for the second example: turning an approved pay spreadsheet
into rules. The X++ model and the Python reference are both written from this page, by
authors who did not see each other's code. If the two disagree, this page decides.

## 1. Situation

Northlake Instruments Ltd. (fictional) pays by role, title level and department. Until now
this lived in a spreadsheet that finance approved every period. The company wants the same
results from written rules, and wants a person to decide whenever a case is unclear.

**The code never guesses.** A line is either calculated by exactly one rule, or it waits for
a person.

The approved spreadsheet stays an input here on purpose: the rules run beside it until everyone
trusts them. When it is retired, another check must replace it, such as a limit on hours.

This is gross pay for a fixed period, from hours and an hourly rate. Tax, deductions,
overtime, employer contributions, vacation pay and payroll law are out of scope, so the journal
is not the full payroll cost. All people and amounts are synthetic.

## 2. Inputs

| Input | Fields |
|---|---|
| Run | run, period start, period end, journal name, pay expense account, accrued wages payable account |
| Title map | raw title, role, who approved it, when |
| Pay rules | rule, role, level (blank = any), department (blank = any), hourly rate, valid from, valid to |
| Employees | line number, employee, raw title, level (may be blank), department, hours |
| Approved pay | employee, amount |

- The run also records who created it.
- A **raw title** is what the old system says, for example `Sr. Whse Lead`. The title map
  turns it into a standard **role**. Only entries approved by a person are in the map.
- Codes are compared without regard to upper or lower case. For raw titles, leading,
  trailing and repeated spaces are ignored too.
- Two rules with the same role, level and department cannot have overlapping dates. The
  import refuses them. `Valid to` is inclusive, and blank means no end.
- Amounts are rounded to 2 decimals, half away from zero.

## 3. Finding the rule

For a role, level, department and date:

1. Keep the rules with the same role, that are valid on the date, whose level is blank or
   equal, and whose department is blank or equal.
2. Count the filled fields among level and department. The rules with the highest count are
   the **best rules**.
3. Exactly one best rule: it applies. None: no rule fits. More than one: a tie.

A rule for the level alone and a rule for the department alone tie, even at the same rate.
The page does not say which matters more, so a person must.

A level or department that no rule names gets the general rule. If that was a typing mistake, `P08`
shows it as long as the approved file is used.

The date is the **period end**. Pay is `round(hours x hourly rate)`.

## 4. Line checks

Every code that applies is reported, in code order, joined with `;`.

| Code | When | Needs |
|---|---|---|
| `P01` | the raw title is not in the title map, or is blank | |
| `P02` | the employee appears more than once (every copy) | |
| `P03` | no rule fits | a role |
| `P04` | two or more best rules tie | a role |
| `P05` | the rule that applies at the period start is not the same single rule | exactly one best rule at the period end |
| `P06` | hours are zero or negative | |
| `P07` | there is no approved amount for the employee | |
| `P08` | the calculated amount differs from the approved amount | a calculated amount and an approved amount |
| `P09` | an approved amount exists for an employee who is not in the run | |

- An amount is calculated when exactly one best rule exists at the period end and hours are
  positive. Only then is the rule stored on the line. Copies of a repeated employee (`P02`) are
  still calculated. With `P05` the amount is still shown, so the
  reviewer can see it, but the line waits.
- `P09` creates a line of its own, with the employee and the approved amount and nothing else.
  Its line number is blank (0 in D365), and such lines follow the others, ordered by employee.

A line without codes is `Calculated`. A line with codes is `Open`.

## 5. A person decides

An `Open` line can be closed in two ways:

1. **Fix the source** (a title, a rule, hours, the approved file) and calculate again.
2. **Approve an amount once**, with a reason. The line becomes `Approved` and pays that
   amount. The decision stores the amount, reason, user and time.

Rules for a decision:

- the reason is required, and the amount must be zero or positive;
- the person who created the run cannot decide on its lines. Loading the approved file has a privilege
  of its own, so that it can be given to someone else than the person who loads rules and hours;
- the amount is not limited by the code: the reason and the stored case make it visible afterwards.
  A company may want a second approval above a limit;
- lines with `P02` or `P09` cannot be approved, because it is unclear who would be paid: the
  source must be fixed;
- a decision counts only for the case that person saw: the employee, raw title, level,
  department, hours, codes, calculated amount and approved amount. If any of these differs in a
  later calculation, the decision lapses and the line gets the status its codes now give it. A
  lapsed decision is kept as history and never comes back.

## 6. Suggestions for unknown titles

Suggestions help with `P01` only. A suggestion names a raw title, a role (or none) and a
reason. It can come from any source, including AI.

- A suggestion changes nothing by itself. A person accepts or rejects it, and the user and
  time are stored.
- Accepting adds the title to the title map. From then on it is an ordinary map entry.
- A suggestion without a role or with a blank title cannot be accepted. A title that is already
  mapped cannot be accepted again. A suggestion is answered once.
- Suggestions never contain employees, hours, rates or amounts.
- Everything works without suggestions.

## 7. Journal and reconciliation

When no line is `Open` and at least one line pays more than zero, one general journal can be
created, dated the period end. It is **not posted**: finance reviews and posts it.

- Debit the pay expense account per department, with the department as financial dimension.
- Credit the accrued wages payable account with the total, without a department.
- A `Calculated` line pays its calculated amount, an `Approved` line its approved-once amount.
- Lines are ordered by department, with the credit last. Departments that sum to zero are left
  out. All lines share one voucher.

Creating the journal calculates the run again in the same transaction. If that opens a line,
no journal is created. A department that does not exist as a dimension value stops the journal too.

A run gets one journal only, and nothing in the run changes afterwards. If finance deletes the journal
without posting it, the next calculation frees the run. The accounts, amounts
and date of its lines cannot be changed by hand. A line added by hand shows up in reconciliation.

Reconciliation compares posted with expected amounts for each expense account and department,
and for accrued wages payable, in both directions. The run is `Reconciled` only when the journal
is posted and every difference is zero. If a later run of the reconciliation finds a
difference, the status goes back to `JournalCreated`.
