from datetime import date
from decimal import Decimal as D

import pytest
from conftest import ROOT

from obm_reference import tables
from obm_reference.loader import LoadError, load_dataset

CLEAN = ROOT / "data" / "clean"


def edited_copy(tmp_path, file, old, new):
    content = tables.read_folder(CLEAN)
    tables.write_folder(tmp_path, content)
    path = tmp_path / file
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    return tmp_path


def test_clean_folder_loads_as_typed_rows():
    data = load_dataset(CLEAN)
    assert (data.settings.legal_entity, data.settings.accounting_currency) == ("NLK", "CAD")
    assert data.settings.cutover_date == date(2026, 12, 31)
    assert (len(data.trial_balance), len(data.open_items), len(data.account_map)) == (40, 31, 32)
    assert data.rate("usd") == D("1.3742") and data.rate("CAD") == 1 and data.rate("GBP") is None
    assert data.trial_balance[0].debit == D("184320.55")
    assert data.open_items[0].invoice_date == date(2026, 10, 14)
    assert data.target.customers["c-1001"].default_department == "SALES"


def test_inactive_departments_are_not_loaded_as_active():
    assert set(load_dataset(CLEAN).target.departments) == {"sales", "ops", "service", "admin"}


def test_blank_amount_is_zero(tmp_path):
    folder = edited_copy(tmp_path, tables.TRIAL_BALANCE, "1,1010,,184320.55,0.00", "1,1010,,184320.55,")
    assert load_dataset(folder).trial_balance[0].credit == 0


@pytest.mark.parametrize(
    "file, old, new, message",
    [
        (tables.TRIAL_BALANCE, "184320.55", "184320.555", "more than two decimals"),
        (tables.TRIAL_BALANCE, "184320.55", "184,320.55", "more values than the header"),
        (tables.TRIAL_BALANCE, "2,1020", "1,1020", "line number"),
        (tables.ACCOUNT_MAP, "1020,Ledger", "1020,Asset", "not one of"),
        (tables.ACCOUNT_MAP, "1020,Ledger", "1010,Ledger", "mapped twice"),
        (tables.OPEN_ITEMS, "1,Customer", "1,Employee", "not one of"),
        (tables.OPEN_ITEMS, "2026-10-14", "14/10/2026", "line 1"),
        (tables.RATES, "1.3742", "0", "greater than zero"),
        (tables.RATES, "1.3742", "1.37x", "not a number"),
    ],
)
def test_a_file_that_cannot_be_read_as_data_stops_the_load(tmp_path, file, old, new, message):
    with pytest.raises(LoadError, match=message):
        load_dataset(edited_copy(tmp_path, file, old, new))
