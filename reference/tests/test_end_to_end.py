"""Whole runs: the clean sample, the sample with seeded defects, and the volume scenario."""

import filecmp
import json
import sys
from decimal import Decimal as D

import pytest
from conftest import ROOT

from obm_reference import tables, volume
from obm_reference.batch import run
from obm_reference.cli import main
from obm_reference.faults import FAULTS, detected, run_with_fault
from obm_reference.loader import load_dataset
from obm_reference.seeding import score
from obm_reference.validation import validate

sys.path.insert(0, str(ROOT / "tools"))
import build_defects  # noqa: E402

CLEAN = ROOT / "data" / "clean"
DEFECTS = ROOT / "data" / "defects"


# --- clean sample: control totals of the authored data ------------------------


def test_clean_sample_passes_every_gate():
    validation = validate(load_dataset(CLEAN))
    assert validation.gates == ()
    assert [r.line_number for r in validation.trial_balance if r.status == "Skipped"] == [10]
    assert all(r.status == "Valid" for r in validation.trial_balance if r.line_number != 10)
    assert all(r.status == "Valid" for r in validation.open_items)
    totals = validation.totals
    assert totals.debit == totals.credit == D("3097649.60")
    assert totals.customer_items == totals.customer_control == D("232155.75")
    assert totals.vendor_items == totals.vendor_control == D("109129.96")


def test_clean_sample_reconciles_to_the_cent():
    result = run(load_dataset(CLEAN))
    recon = result.reconciliation
    assert recon.status == "Reconciled" and recon.differences == []
    posted = {(l.check, l.main_account, l.department, l.party): l.posted for l in recon.lines}
    assert posted[("Clearing", "999000", "", "")] == D("0.00")
    assert posted[("Control", "120000", "", "")] == D("232155.75")
    assert posted[("Control", "200000", "", "")] == D("-109129.96")
    # Retained earnings: 432,881.69 brought forward plus revenue 2,176,730.50 less expenses 2,038,287.15.
    assert posted[("MainAccount", "310000", "", "")] == D("-571325.04")
    # 1010 and 1020 share a main account; 2200 and 2210 net; 1900 and 1910 cancel out.
    assert posted[("MainAccount", "110100", "", "")] == D("196820.55")
    assert posted[("MainAccount", "220000", "", "")] == D("-14435.25")
    assert not any(k[1] in ("190000", "145000") for k in posted)
    assert posted[("Customer", "", "", "C-1004")] == D("31542.42")
    assert posted[("Vendor", "", "", "V-2003")] == D("-37836.05")
    assert {name: len(j.lines) for name, j in result.batch.journals.items()} == {"Ledger": 16, "Customer": 17, "Vendor": 14}
    assert sum(e.amount for e in result.books.ledger) == 0


def test_clean_sample_has_amounts_that_round_on_an_exact_half():
    # 18,875.00 x 1.3742 = 25,938.025 and -775.00 x 1.3742 = -1,065.005.
    amounts = {i.line_number: i.amount_accounting for i in load_dataset(CLEAN).open_items}
    assert (amounts[23], amounts[25]) == (D("25938.03"), D("-1065.01"))


# --- sample with seeded defects -----------------------------------------------

EXPECTED_TRIAL_BALANCE_CODES = {
    5: "T06", 9: "T05", 12: "T04", 15: "T06", 18: "T02", 29: "T03", 31: "T03",
    34: "T04", 35: "T02", 37: "T02;T04", 39: "T01",
}
EXPECTED_OPEN_ITEM_CODES = {
    4: "I02", 5: "I02", 6: "I01", 9: "I05", 14: "I03", 17: "I05;I06",
    21: "I06", 22: "I06", 26: "I04", 28: "I01", 29: "I07",
}


def test_defect_sample_reports_exactly_the_seeded_codes():
    validation = validate(load_dataset(DEFECTS))
    assert {r.line_number: r.code_text for r in validation.trial_balance if r.codes} == EXPECTED_TRIAL_BALANCE_CODES
    assert {r.line_number: r.code_text for r in validation.open_items if r.codes} == EXPECTED_OPEN_ITEM_CODES
    assert validation.gates == ("B01", "B02", "B03", "B04")


def test_defect_sample_covers_every_row_code():
    seeded = {r["code"] for r in tables.read_table(DEFECTS / tables.SEEDED_DEFECTS)}
    assert seeded == {f"T0{n}" for n in range(1, 7)} | {f"I0{n}" for n in range(1, 8)} | {"B01", "B02", "B03", "B04"}


def test_defect_sample_matches_its_seeded_record():
    result = score(validate(load_dataset(DEFECTS)), tables.read_table(DEFECTS / tables.SEEDED_DEFECTS))
    assert result == {"seeded": 28, "caught": 28, "missed": [], "false_positives": []}


def test_defect_sample_creates_no_journals():
    result = run(load_dataset(DEFECTS))
    assert result.batch.journals is None and result.reconciliation is None


def test_committed_defect_sample_is_what_the_build_script_writes(tmp_path):
    build_defects.build(CLEAN, tmp_path)
    names = tables.DATA_FILES + [tables.SETTINGS, tables.SEEDED_DEFECTS]
    assert filecmp.cmpfiles(DEFECTS, tmp_path, names, shallow=False) == (names, [], [])


def test_score_reports_missed_and_unseeded_findings():
    validation = validate(load_dataset(DEFECTS))
    seeded = [
        {"file": "trial_balance", "line_number": "39", "code": "T01"},
        {"file": "trial_balance", "line_number": "1", "code": "T02"},
        {"file": "open_items", "line_number": "15", "code": "B03"},
    ]
    result = score(validation, seeded)
    assert (result["seeded"], result["caught"]) == (3, 2)
    assert result["missed"] == [("trial_balance", "1", "T02")]
    assert ("batch", "", "B01") in result["false_positives"] and len(result["false_positives"]) == 26


# --- command line -------------------------------------------------------------


def test_cli_run_writes_results_for_the_clean_sample(tmp_path, capsys):
    assert main(["run", "--data", str(CLEAN), "--out", str(tmp_path)]) == 0
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["reconciliation"] == {
        "status": "Reconciled", "lines": 31, "differences": 0, "residual": "0.00", "unposted_journals": [],
    }
    assert len(tables.read_table(tmp_path / "journal_lines.csv")) == 47
    assert len(tables.read_table(tmp_path / "reconciliation.csv")) == 31
    assert "Reconciled" in capsys.readouterr().out


def test_cli_run_stops_at_the_gates_for_the_defect_sample(tmp_path, capsys):
    assert main(["run", "--data", str(DEFECTS), "--out", str(tmp_path)]) == 1
    assert not (tmp_path / "journal_lines.csv").exists()
    assert len(tables.read_table(tmp_path / "trial_balance_results.csv")) == 40
    assert "B01, B02, B03, B04" in capsys.readouterr().out
    seeded = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))["seeded_defects"]
    assert (seeded["seeded"], seeded["caught"], seeded["missed"], seeded["false_positives"]) == (28, 28, [], [])


def test_cli_faults_reports_every_fault_as_detected(tmp_path, capsys):
    assert main(["faults", "--data", str(CLEAN), "--out", str(tmp_path)]) == 0
    rows = tables.read_table(tmp_path / "faults.csv")
    assert len(rows) == len(FAULTS) and all(row["detected"] == "Yes" for row in rows)
    assert "10 of 10 faults detected" in capsys.readouterr().out


# --- volume scenario ----------------------------------------------------------


@pytest.fixture(scope="module")
def volume_folder(tmp_path_factory):
    folder = tmp_path_factory.mktemp("volume")
    volume.generate(folder)
    return folder


def test_volume_generation_is_deterministic(volume_folder, tmp_path):
    volume.generate(tmp_path)
    names = tables.DATA_FILES + [tables.SETTINGS]
    for part in ("clean", "defects"):
        assert filecmp.cmpfiles(volume_folder / part, tmp_path / part, names, shallow=False) == (names, [], [])
    assert (tmp_path / "defects" / tables.SEEDED_DEFECTS).read_bytes() == (
        volume_folder / "defects" / tables.SEEDED_DEFECTS
    ).read_bytes()


def test_another_seed_gives_another_scenario(volume_folder, tmp_path):
    volume.generate(tmp_path, seed=7, trial_balance_rows=60, open_items=300)
    data = load_dataset(tmp_path / "clean")
    assert (len(data.trial_balance), len(data.open_items)) == (60, 300)
    assert run(data).reconciliation.status == "Reconciled"


def test_volume_clean_passes_and_reconciles(volume_folder):
    data = load_dataset(volume_folder / "clean")
    assert (len(data.trial_balance), len(data.open_items)) == (200, 5000)
    result = run(data)
    assert result.batch.validation.gates == ()
    assert not any(r.codes for r in result.batch.validation.trial_balance + result.batch.validation.open_items)
    assert result.reconciliation.status == "Reconciled"
    assert len(result.books.parties) == 5000


def test_volume_defects_match_the_seeded_record(volume_folder):
    seeded = tables.read_table(volume_folder / "defects" / tables.SEEDED_DEFECTS)
    result = score(validate(load_dataset(volume_folder / "defects")), seeded)
    assert 90 <= result["seeded"] <= 120
    assert result["missed"] == [] and result["false_positives"] == []
    assert result["caught"] == result["seeded"]


@pytest.mark.parametrize("fault", FAULTS, ids=lambda f: f.name)
def test_volume_fault_is_detected(volume_folder, fault):
    assert detected(fault, run_with_fault(load_dataset(volume_folder / "clean"), fault))
