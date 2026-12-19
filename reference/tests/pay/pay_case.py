"""A pay run small enough to check by hand. Unless a test says otherwise, everybody is a
CLERK in OPS with 10 hours at 20.00, and 200.00 is in the approved file."""

from datetime import date, datetime
from decimal import Decimal as D
from pathlib import Path

from obm_reference.model import key
from pay_reference.model import ApprovedPay, Employee, PayData, PayRule, Settings, TitleEntry, title_key
from pay_reference.run import PayRun

ROOT = Path(__file__).resolve().parents[3]
START, END = date(2027, 1, 1), date(2027, 1, 15)
NOW = datetime(2027, 1, 18, 9, 0)
REVIEWER = "reviewer"
SETTINGS = Settings("RUN1", START, END, "PAY", "610000", "215000", created_by="creator")


def rule(name, rate="20.00", level="", department="", role="CLERK", start="2026-01-01", end=None) -> PayRule:
    return PayRule(name, role, level, department, D(rate), date.fromisoformat(start), date.fromisoformat(end) if end else None)


def person(line=1, employee=None, title="Clerk", level="", department="OPS", hours="10") -> Employee:
    return Employee(line, employee or f"E{line}", title, level, department, D(hours))


def approved_file(amounts: dict[str, str]) -> dict[str, ApprovedPay]:
    return {key(employee): ApprovedPay(employee, D(amount)) for employee, amount in amounts.items()}


def make_run(people=None, rules=None, approved=None) -> PayRun:
    """A calculated run. `approved` maps employees to amounts."""
    people = [person()] if people is None else people
    titles = [TitleEntry("Clerk", "CLERK", "hr", NOW), TitleEntry("Sr. Whse Lead", "LEAD-HAND", "hr", NOW)]
    run = PayRun(
        PayData(
            settings=SETTINGS,
            title_map={title_key(t.raw_title): t for t in titles},
            rules=[rule("R1")] if rules is None else rules,
            employees=people,
            approved=approved_file({p.employee: "200.00" for p in people} if approved is None else approved),
        )
    )
    run.calculate()
    return run


def only_line(**changes):
    """The single line of a run with one employee."""
    (line,) = make_run(**changes).lines
    return line


def codes(run: PayRun) -> dict:
    return {line.line_number or line.employee: line.code_text for line in run.lines}
