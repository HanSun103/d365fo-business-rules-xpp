"""What the import reads, and what it refuses."""

import shutil
from datetime import date, datetime
from decimal import Decimal as D

import pytest
from pay_case import ROOT

from pay_reference import files
from pay_reference.loader import LoadError, load_run

CLEAN = ROOT / "data" / "pay" / "clean"


@pytest.fixture
def folder(tmp_path):
    shutil.copytree(CLEAN, tmp_path / "run")
    return tmp_path / "run"


def append(folder, name, *rows):
    with (folder / name).open("a", encoding="utf-8", newline="") as handle:
        handle.writelines(row + "\n" for row in rows)


def test_the_clean_files_are_read():
    data = load_run(CLEAN)
    settings = data.settings
    assert (settings.period_start, settings.period_end) == (date(2027, 1, 1), date(2027, 1, 15))
    assert (settings.created_by, settings.expense_account, settings.accrual_account) == ("payroll.admin", "610000", "215000")
    entry = data.title_map["sr. whse lead"]
    assert (entry.role, entry.approved_by, entry.approved_at) == ("SC-SUPV", "hr.reviewer", datetime(2026, 12, 10, 10, 0))
    new, old = [r for r in data.rules if r.role == "DRIVER"]
    assert (old.rate, old.valid_to, new.valid_from, new.valid_to) == (D("27.95"), date(2026, 12, 31), date(2027, 1, 1), None)
    assert data.employees[5].hours == D("45.00") and data.approved["e-1006"].amount == D("1489.50")


@pytest.mark.parametrize(
    "name, row, message",
    [
        (files.RULES, "X1,DRIVER,,,30.00,2028-01-01,", "R15 and X1 have the same scope and overlapping dates"),
        (files.RULES, "X1,acct-clerk,sr,,30.00,2020-01-01,2026-01-01", "R23 and X1 have the same scope"),
        (files.RULES, "r01,DRIVER,JR,,30.00,2027-01-01,", "'r01' is used more than once"),
        (files.RULES, "X1,DRIVER,JR,,0.00,2027-01-01,", "a rate above zero"),
        (files.RULES, "X1,DRIVER,JR,,30.00,2027-01-02,2027-01-01", "an end after its start"),
        (files.RULES, "X1,DRIVER,JR,,30.00,,", "'' is not a date"),
        (files.TITLE_MAP, "SALES  rep,BUYER,hr.reviewer,2026-12-10T10:00", "'sales rep' is used more than once"),
        (files.TITLE_MAP, "Stock Clk,STOREKEEPER,,", "who approved it"),
        (files.APPROVED_PAY, "e-1001,10.00", "'e-1001' is used more than once"),
        (files.APPROVED_PAY, "E-2000,10.005", "more than two decimals"),
        (files.APPROVED_PAY, "E-2000,ten", "'ten' is not a number"),
        (files.EMPLOYEES, "40,E-2000,Sales Rep,,SALES,10", "'40' is used more than once"),
    ],
)
def test_the_import_refuses(folder, name, row, message):
    append(folder, name, row)
    with pytest.raises(LoadError, match=message):
        load_run(folder)


def test_a_rule_may_start_the_day_after_the_one_before_it_ends(folder):
    append(folder, files.RULES, "X1,DRIVER,JR,,30.00,2026-01-01,2026-12-31", "X2,DRIVER,JR,,31.00,2027-01-01,")
    assert len(load_run(folder).rules) == 27
