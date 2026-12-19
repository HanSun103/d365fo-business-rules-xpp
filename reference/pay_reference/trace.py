"""Say in plain language how a line got its amount."""

from __future__ import annotations

from decimal import Decimal

from obm_reference.model import round_money

from .model import PayData, PayLine, PayRule
from .rules import best_rules, fitting_rules

Step = tuple[str, str]  # (step, sentence)


def explain(line: PayLine, data: PayData) -> list[Step]:
    if line.line_number is None:
        return [("Approved file", f"{line.employee} has an approved amount of {_money(line.approved)} but is not in the run.")]
    steps = [_title(line)]
    if "P02" in line.codes:
        steps.append(("Employee", f"{line.employee} appears more than once in the run."))
    if line.role:
        steps += _rule(line, data)
    steps += [_amount(line), _approved(line)]
    if line.decision:
        d = line.decision
        steps.append(("Decision", f"{d.user} approved {_money(d.amount)} once: {d.reason}"))
    return steps


def _title(line: PayLine) -> Step:
    if not line.role:
        return "Title", f"'{line.raw_title}' is not in the title map." if line.raw_title else "The title is blank."
    return "Title", f"'{line.raw_title}' means role {line.role}."


def _rule(line: PayLine, data: PayData) -> list[Step]:
    where = (data.rules, line.role, line.level, line.department)
    end, start = data.settings.period_end, data.settings.period_start
    best = best_rules(*where, end)
    if not best:
        level = f"level {line.level}" if line.level else "no level"
        return [("Rule", f"No rule fits {line.role}, {level}, department {line.department} on {end}.")]
    if len(best) > 1:
        return [("Rule", f"{_list(best)} fit equally well. The rules do not say which one counts.")]
    winner = best[0]
    others = [rule for rule in fitting_rules(*where, end) if rule != winner]
    why = f"It is more specific than {_list(others)}." if others else "No other rule fits."
    steps = [("Rule", f"{_name(winner)} applies. {why}")]
    if "P05" in line.codes:
        before = best_rules(*where, start)
        was = f"{_list(before)} at {before[0].rate}" if len(before) == 1 else "not one clear rule"
        steps.append(("Rate change", f"On {start} it was {was}. The rule on {end} is used: {winner.rule} at {winner.rate}."))
    return steps


def _amount(line: PayLine) -> Step:
    if line.rule is None:
        why = "the role is unknown" if not line.role else f"hours are {line.hours}" if line.hours <= 0 else "no single rule applies"
        return "Amount", f"Not calculated: {why}."
    exact = line.hours * line.rule.rate
    rounded = "" if exact == round_money(exact) else f"{exact.normalize():,f}, rounded to "
    return "Amount", f"{line.hours} hours x {line.rule.rate} = {rounded}{_money(line.calculated)}."


def _approved(line: PayLine) -> Step:
    if line.approved is None:
        return "Approved file", "There is no approved amount for this employee."
    if line.calculated is None:
        return "Approved file", f"The approved amount is {_money(line.approved)}."
    difference = line.approved - line.calculated
    if difference == 0:
        return "Approved file", f"Matches the approved amount of {_money(line.approved)}."
    word = "more" if difference > 0 else "less"
    return "Approved file", f"The approved amount is {_money(line.approved)}, {_money(abs(difference))} {word}."


def _name(rule: PayRule) -> str:
    parts = [f"{label} {value}" for label, value in (("level", rule.level), ("department", rule.department)) if value]
    return f"{rule.rule} ({' and '.join(parts) or 'general'})"


def _list(rules: list[PayRule]) -> str:
    return " and ".join(_name(rule) for rule in rules)


def _money(amount: Decimal) -> str:
    return f"{amount:,.2f}"
