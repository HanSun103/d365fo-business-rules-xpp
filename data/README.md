# Sample data

All companies, accounts and amounts are synthetic.

| Folder | Contents |
|---|---|
| `clean/` | A batch that passes every gate and reconciles to the cent. |
| `defects/` | The same batch with the defects listed in `defects/seeded_defects.csv`. Rebuilt from `clean/` by `tools/build_defects.py`; do not edit by hand. |

The volume scenario (200 trial balance rows, 5,000 open items) is not stored. It is
written to `out/volume` by `uv run python -m obm_reference generate --out out/volume` and is
the same on every run for the same seed.

| File | Columns |
|---|---|
| `batch.json` | legal entity, accounting currency, cutover date, clearing account, posting profile |
| `account_map.csv` | `legacy_account`, `treatment`, `main_account` |
| `cutover_rates.csv` | `currency`, `rate` (accounting currency per 1 unit) |
| `trial_balance.csv` | `line_number`, `legacy_account`, `department`, `debit`, `credit` |
| `open_items.csv` | `line_number`, `party_type`, `party_account`, `invoice`, `invoice_date`, `due_date`, `currency`, `amount_currency`, `amount_accounting` |
| `target/*.csv` | What already exists in D365: main accounts, departments (with an active flag), customers and vendors (with a default department), and the control account of each posting profile. |

Dates are ISO (`2026-12-31`). Amounts have two decimals and a dot as decimal separator.

## Pay rules

The second example, for [docs/PAY_RULES.md](../docs/PAY_RULES.md). Employees are codes only.

| Folder | Contents |
|---|---|
| `pay/clean/` | 40 employees, 25 rules. Every amount matches the approved file to the cent. |
| `pay/exceptions/` | The same run with the cases listed in `seeded_cases.csv`. Rebuilt from `pay/clean/` by `tools/build_pay_exceptions.py`; do not edit by hand. |
| `pay/review/` | What people answered to those exceptions: suggestions for unknown titles, and amounts approved once. One decision is refused and one has lapsed. |

The volume scenario (2,000 employees) is written to `out/pay_volume` by
`uv run python -m pay_reference generate --out out/pay_volume`.

| File | Columns |
|---|---|
| `pay/roles.csv` | `role`, `name` |
| `run.json` | run, period start and end, journal name, expense and accrual account, who created the run |
| `title_map.csv` | `raw_title`, `role`, `approved_by`, `approved_at` |
| `pay_rules.csv` | `rule`, `role`, `level` and `department` (blank = any), `hourly_rate`, `valid_from`, `valid_to` (inclusive, blank = no end) |
| `employees.csv` | `line_number`, `employee`, `raw_title`, `level`, `department`, `hours` |
| `approved_pay.csv` | `employee`, `amount` |
| `suggestions.csv` | `raw_title`, `role`, `reason`, `answer` (accept, reject or blank), `user`, `time` |
| `decisions.csv` | `line_number`, `amount`, `reason`, `user`, `time`, and the case the person saw: `seen_employee`, `seen_raw_title`, `seen_level`, `seen_department`, `seen_hours`, `seen_codes`, `seen_calculated`, `seen_approved` |

# Job titles

`titles/` holds the AI test: `roles.csv` (the standard roles with known titles), `dev.csv` and
`test.csv` (the cases with their right answers) and `runs/` (the recorded AI answers). The cases are
written by `ai_test/build_cases.py`.

Adapted from Statistics Canada, National Occupational Classification (NOC) 2021 Version 1.0, accessed
19 December 2026. This does not constitute an endorsement by Statistics Canada of this product. Titles
shown unchanged (`known_titles`, `noc_title`): Source: Statistics Canada, National Occupational
Classification (NOC) 2021 Version 1.0. Reproduced and distributed on an "as is" basis with the permission
of Statistics Canada.
