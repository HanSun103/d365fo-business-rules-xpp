# Power BI report

The CSV files in this folder hold the same measured results as the web page. They are written by
`uv run python tools/export_powerbi.py`.

## Load the data

1. In Power BI Desktop choose **Get data > Text/CSV** and load the five files.
2. In Power Query, check that amounts and hours are *Decimal number* and `line_key` is *Whole number*.
3. In **Model view**, connect `pay_lines[line_key]` (one) to `pay_reasons[line_key]` (many), and set
   the filter direction to *Both*, so that a reason can filter the pay lines.

## Measures

```
Differences = CALCULATE(COUNTROWS(reconciliation), reconciliation[difference] <> 0)
Net difference = SUM(reconciliation[difference])
Lines waiting = COALESCE(CALCULATE(COUNTROWS(pay_lines), pay_lines[status] = "Open"), 0)
Right when suggested =
    VAR Right_ = CALCULATE(SUM(ai_methods[titles]), ai_methods[result] = "Right role")
    VAR Wrong_ = CALCULATE(SUM(ai_methods[titles]), ai_methods[result] = "Wrong role")
    RETURN DIVIDE(Right_, Right_ + Wrong_)
```

## Three pages

| Page | What to put on it | What it should tell the reader |
|---|---|---|
| Reconciliation | Slicer on `scenario`. Matrix with `check` and `name` as rows and expected, posted and difference as values. Card with *Differences*. | With *Invoice on the wrong customer* selected, only *Each customer* shows a difference. |
| Pay review | Card with *Lines waiting*. Bar chart of `reason` by count. Table of pay lines with `how_it_was_reached`. | Why each line waits, and how each amount was reached. |
| AI suggestions | 100% stacked bar: `method` by `titles`, coloured by `result`. Table with *Right when suggested* per method. Table from `ai_suggestions`. | Fewer wrong suggestions, and how much work is left. |

Set the conditional format of `difference` to red when it is not zero. Put "Synthetic data" in the
report title.
