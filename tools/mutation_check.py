"""Do the tests really guard the rules?

Each mutation below changes one rule in a temporary copy of the reference code.
The rule tests must then fail. A mutation that leaves them green is a survivor:
a rule that could be broken without anyone noticing.

The end-to-end tests are left out on purpose, so a kill means a hand-worked
expectation pins the rule, not that some large run happened to change.

Run: uv run python tools/mutation_check.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# (file, rule that is broken, original text, replacement)
OBM_MUTATIONS = [
    ("model.py", "rounding is half to even", "rounding=ROUND_HALF_UP", 'rounding="ROUND_HALF_EVEN"'),
    ("model.py", "rounding is half towards zero", "rounding=ROUND_HALF_UP", 'rounding="ROUND_HALF_DOWN"'),
    ("model.py", "keys are case sensitive", "code.strip().casefold()", "code.strip()"),
    ("validation.py", "T01 never fires", "    if mapping is None:\n        codes.append(\"T01\")", "    if False:\n        codes.append(\"T01\")"),
    ("validation.py", "T05 never fires", "if main_account not in data.target.main_accounts:", "if False:"),
    ("validation.py", "I04 never fires", "        codes.append(\"I04\")", "        pass"),
    ("validation.py", "T02 accepts a negative credit", "row.debit < 0 or row.credit < 0 or (", "row.debit < 0 or ("),
    ("validation.py", "T02 accepts debit and credit together", "(row.debit != 0 and row.credit != 0)", "False"),
    ("validation.py", "T03 needs three copies", "copies[_trial_balance_key(row)] > 1", "copies[_trial_balance_key(row)] > 2"),
    ("validation.py", "T03 ignores the department", "return key(row.legacy_account), key(row.department)", 'return key(row.legacy_account), ""'),
    ("validation.py", "T04 rejects a blank department", "if key(row.department) and key(row.department) not in", "if key(row.department) not in"),
    ("validation.py", "T06 ignores control accounts", "reserved = data.control_accounts() | {", "reserved = {"),
    ("validation.py", "T06 ignores retained earnings accounts", "mapping.treatment in (LEDGER, RETAINED_EARNINGS) and", "mapping.treatment == LEDGER and"),
    ("validation.py", "zero rows are Valid, not Skipped", "elif row.debit == 0 and row.credit == 0:", "elif False:"),
    ("validation.py", "I01 looks in customers and vendors alike", "not in data.target.parties(item.party_type):", "not in data.target.customers | data.target.vendors:"),
    ("validation.py", "I02 compares blank invoices", "if not invoice_is_blank and copies[", "if copies["),
    ("validation.py", "I02 ignores the party type", "return item.party_type, key(item.party_account), key(item.invoice)", 'return "", key(item.party_account), key(item.invoice)'),
    ("validation.py", "I03 rejects the cutover date itself", "item.invoice_date > data.settings.cutover_date", "item.invoice_date >= data.settings.cutover_date"),
    ("validation.py", "I05 compares without rounding", "elif round_money(item.amount_currency * rate) != item.amount_accounting:", "elif item.amount_currency * rate != item.amount_accounting:"),
    ("validation.py", "I06 accepts a zero amount", "if invoice_is_blank or item.amount_currency == 0:", "if invoice_is_blank:"),
    ("validation.py", "I07 rejects due date equal to invoice date", "item.due_date < item.invoice_date", "item.due_date <= item.invoice_date"),
    ("validation.py", "B02 tolerates one cent", "if totals.debit != totals.credit:", 'if abs(totals.debit - totals.credit) > Decimal("0.01"):'),
    ("validation.py", "B03 tolerates one cent", "if totals.customer_items != totals.customer_control:", 'if abs(totals.customer_items - totals.customer_control) > Decimal("0.01"):'),
    ("validation.py", "B04 takes the control balance as debit less credit", "vendor_control=-control_balance(VENDOR_CONTROL)", "vendor_control=control_balance(VENDOR_CONTROL)"),
    ("validation.py", "B03 and B04 use the currency amount", "(i.amount_accounting for i in data.open_items", "(i.amount_currency for i in data.open_items"),
    ("validation.py", "B05 never fires", "if not data.trial_balance:", "if False:"),
    ("validation.py", "B01 never fires", "if any_row_rejected:", "if False:"),
    ("validation.py", "B06 never fires", "if key(data.settings.clearing_account) not in data.target.main_accounts:", "if False:"),
    ("validation.py", "B07 looks at customer control only", "> 1 for party_type in PARTY_TYPES)", "> 1 for party_type in PARTY_TYPES[:1])"),
    ("validation.py", "B07 counts legacy accounts, not main accounts", "if any(len(data.control_accounts(party_type)) > 1 for", "if any(sum(m.treatment.startswith(party_type) for m in data.account_map.values()) > 1 for"),
    ("validation.py", "B08 looks at vendors only", "data, party_type) for party_type in PARTY_TYPES)", "data, party_type) for party_type in PARTY_TYPES[1:])"),
    ("validation.py", "B08 accepts a missing posting profile", "return account is None or key(account)", "return account is not None and key(account)"),
    ("validation.py", "B08 fires without open items", "    if not any(item.party_type == party_type for item in data.open_items):", "    if False:"),
    ("journals.py", "a journal without lines is created", "for name in JOURNALS if lines[name]}", "for name in JOURNALS}"),
    ("journals.py", "retained earnings keeps the department", "if mapping.treatment == RETAINED_EARNINGS:", "if False:"),
    ("journals.py", "zero groups get a line", "if sums[target] != 0}", "if True}"),
    ("journals.py", "rejected and skipped rows are grouped", "if row.line_number in valid:", "if True:"),
    ("journals.py", "vendor invoices are debits", "amount = item.amount_currency if party_type == CUSTOMER else -item.amount_currency", "amount = item.amount_currency"),
    ("posting.py", "posting does not round", "amount = round_money((line.debit - line.credit) * line.exchange_rate)", "amount = (line.debit - line.credit) * line.exchange_rate"),
    ("posting.py", "posting ignores the exchange rate", "(line.debit - line.credit) * line.exchange_rate)", "(line.debit - line.credit))"),
    ("posting.py", "party default department is not applied", "department = party.default_department", "department = line.department"),
    ("reconciliation.py", "clearing is compared per department", 'posted[(CLEARING, data.settings.clearing_account, "", "")] += entry.amount', 'posted[(CLEARING, data.settings.clearing_account, entry.department, "")] += entry.amount'),
    ("reconciliation.py", "control accounts are compared per department", 'posted[(CONTROL, account, "", "")] += entry.amount', 'posted[(CONTROL, account, entry.department, "")] += entry.amount'),
    ("reconciliation.py", "unexpected postings are not reported", "sorted(expected.keys() | posted.keys(),", "sorted(expected.keys(),"),
    ("reconciliation.py", "vendor items are expected as a debit", "amount = item.amount_accounting if item.party_type == CUSTOMER else -item.amount_accounting", "amount = item.amount_accounting"),
    ("reconciliation.py", "unposted journals do not matter", "if self.unposted_journals or self.differences", "if self.differences"),
    ("reconciliation.py", "difference is ignored under one dollar", "return self.posted - self.expected", "return (self.posted - self.expected) // 1"),
    ("batch.py", "journals can be created twice", "if self.journals is not None:", "if False:"),
    ("batch.py", "journals are created when a gate fires", "if not self.validate().passed:", "if not self.validate():"),
    ("batch.py", "validation is not repeated at journal creation", "if not self.validate().passed:", "if not (self.validation or self.validate()).passed:"),
]

PAY_MUTATIONS = [
    ("model.py", "repeated spaces in a title matter", '" ".join(raw_title.split())', "raw_title"),
    ("model.py", "valid-to is exclusive", "day <= self.valid_to", "day < self.valid_to"),
    ("model.py", "a decision survives other codes", "            self,\n            employee=", "            self,\n            codes=(),\n            employee="),
    ("model.py", "a decision survives another calculated amount", "            self,\n            employee=", "            self,\n            calculated=None,\n            employee="),
    ("model.py", "a decision survives another approved amount", "            self,\n            employee=", "            self,\n            approved=None,\n            employee="),
    ("model.py", "a decision survives other hours", "            self,\n            employee=", "            self,\n            hours=None,\n            employee="),
    ("model.py", "a decision survives another employee on the line", "            employee=key(self.employee),", '            employee="",'),
    ("model.py", "a decision survives another level", "            level=key(self.level),", '            level="",'),
    ("model.py", "a decision survives another department", "            department=key(self.department),", '            department="",'),
    ("model.py", "a decision survives another raw title", "            raw_title=title_key(self.raw_title),", '            raw_title="",'),
    ("rules.py", "a level rule beats a department rule", "if rule.filled_fields == highest]", "if rule.filled_fields == highest][:1]"),
    ("rules.py", "general rules tie with specific ones", "if rule.filled_fields == highest]", "]"),
    ("rules.py", "a blank level gets level rules too", 'key(rule.level) in ("", key(level))', '(not level or key(rule.level) in ("", key(level)))'),
    ("rules.py", "rules may overlap on one day", "(a.valid_on(b.valid_from) or b.valid_on(a.valid_from))", "a.valid_from == b.valid_from"),
    ("checks.py", "the rule is taken at the period start", "best = best_rules(*where, data.settings.period_end)", "best = best_rules(*where, data.settings.period_start)"),
    ("checks.py", "P01 never fires", '"P01": entry is None', '"P01": False'),
    ("checks.py", "P03 never fires", '"P03": entry is not None and not best', '"P03": False'),
    ("checks.py", "P07 never fires", '"P07": in_file is None', '"P07": False'),
    ("checks.py", "P02 needs three copies", "copies[key(row.employee)] > 1", "copies[key(row.employee)] > 2"),
    ("checks.py", "P04 ignores a tie at equal rates", '"P04": len(best) > 1', '"P04": len({r.rate for r in best}) > 1'),
    ("checks.py", "P05 looks at the rate, not the rule", "and at_start != best", "and [r.rate for r in at_start] != [r.rate for r in best]"),
    ("checks.py", "P06 accepts zero hours", '"P06": row.hours <= 0', '"P06": row.hours < 0'),
    ("checks.py", "P08 tolerates one cent", "calculated != in_file.amount", 'abs(calculated - in_file.amount) > __import__("decimal").Decimal("0.01")'),
    ("checks.py", "P09 never fires", "if code not in copies)", "if False)"),
    ("run.py", "the creator may decide", "if key(decision.user) == key(self.data.settings.created_by):", "if False:"),
    ("run.py", "a repeated employee can be approved", 'NEVER_APPROVED = {"P02", "P09"}', 'NEVER_APPROVED = {"P09"}'),
    ("run.py", "a lapsed decision comes back", "                decision.lapsed = True\n            if not decision.lapsed:", "                continue\n            if not decision.lapsed:"),
    ("run.py", "the run is not calculated again for the journal", '        self.calculate()\n        if self.open_lines:', "        self._require_no_journal()\n        if self.open_lines:"),
    ("run.py", "a journal is created while lines are open", "        if self.open_lines:\n            raise", "        if False:\n            raise"),
    ("suggestions.py", "a mapped title can be overwritten", "if title_key(self.raw_title) in data.title_map:", "if False:"),
    ("journal.py", "departments that sum to zero get a line", "if totals[code] != 0}", "}"),
    ("reconciliation.py", "unexpected postings are not reported", "sorted(expected.keys() | posted.keys(),", "sorted(expected.keys(),"),
    ("reconciliation.py", "an unposted journal does not matter", "if self.journal_posted and not self.differences", "if not self.differences"),
]

# (package, its mutations, the tests that must notice: hand-worked ones only)
SUITES = [
    (
        "obm_reference",
        OBM_MUTATIONS,
        ["reference/tests", "--ignore=reference/tests/test_end_to_end.py", "--ignore=reference/tests/pay"],
    ),
    (
        "pay_reference",
        PAY_MUTATIONS,
        ["reference/tests/pay", "--ignore=reference/tests/pay/test_pay_end_to_end.py"],
    ),
]


def tests_pass(root: Path, tests: list[str]) -> bool:
    """True when the rule tests pass. Anything but a clean pass or a plain test failure is an error."""
    command = [sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", *tests]
    # The copy comes first on the path, and no bytecode is cached, so the mutated source is what runs.
    env = {**os.environ, "PYTHONPATH": str(root / "reference"), "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True)
    if done.returncode not in (0, 1):
        raise RuntimeError(f"pytest could not run (exit {done.returncode}):\n{done.stdout}\n{done.stderr}")
    return done.returncode == 0


def copy_project(destination: Path) -> None:
    ignore = shutil.ignore_patterns("__pycache__", ".pytest_cache")
    for name in ("reference", "data"):
        shutil.copytree(ROOT / name, destination / name, ignore=ignore)
    shutil.copy(ROOT / "pyproject.toml", destination)


def run() -> dict:
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        copy_project(root)
        results = []
        for package, mutations, tests in SUITES:
            if not tests_pass(root, tests):
                raise RuntimeError(f"the tests of {package} fail before any mutation")
            for file, rule, original, replacement in mutations:
                path = root / "reference" / package / file
                source = path.read_text(encoding="utf-8")
                if source.count(original) != 1:
                    raise RuntimeError(f"{package}/{file}: expected exactly one occurrence of: {original}")
                path.write_text(source.replace(original, replacement), encoding="utf-8", newline="\n")
                survived = tests_pass(root, tests)
                path.write_text(source, encoding="utf-8", newline="\n")
                results.append({"package": package, "file": file, "mutation": rule, "killed": not survived})
    survivors = [r for r in results if not r["killed"]]
    return {"mutations": len(results), "killed": len(results) - len(survivors), "survivors": survivors, "results": results}


def main() -> int:
    report = run()
    for result in report["results"]:
        print(f"{'killed  ' if result['killed'] else 'SURVIVED'}  {result['package']}/{result['file']:18} {result['mutation']}")
    print(f"{report['killed']} of {report['mutations']} mutations killed")
    out = ROOT / "out"
    out.mkdir(exist_ok=True)
    (out / "mutation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    return 1 if report["survivors"] else 0


if __name__ == "__main__":
    sys.exit(main())
