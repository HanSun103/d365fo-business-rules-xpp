"""Whole runs: the clean sample, the seeded exceptions, the review, and the volume scenario."""

import filecmp
import json
import sys
from decimal import Decimal as D

import pytest
from pay_case import NOW, ROOT, approved_file

from obm_reference.tables import read_table
from pay_reference import files, volume
from pay_reference.checks import calculate_lines
from pay_reference.cli import main
from pay_reference.faults import FAULTS, detected, run_with_fault
from pay_reference.loader import LoadError, load_run
from pay_reference.review import apply_review
from pay_reference.run import PayRun, finish
from pay_reference.seeding import score
from pay_reference.suggestions import Suggestion

sys.path.insert(0, str(ROOT / "tools"))
import build_pay_exceptions  # noqa: E402

PAY = ROOT / "data" / "pay"
CLEAN, EXCEPTIONS, REVIEW = PAY / "clean", PAY / "exceptions", PAY / "review"
DATA_FILES = [*files.FIELDS, files.SETTINGS]


# --- clean sample -------------------------------------------------------------


def test_clean_sample_matches_the_approved_file_to_the_cent():
    run = PayRun(load_run(CLEAN))
    run.calculate()
    assert len(run.lines) == 40 and not any(line.codes for line in run.lines)
    assert all(line.calculated == line.approved for line in run.lines)
    reconciliation = finish(run).reconciliation
    assert run.status == "Reconciled"
    assert {line.department: line.posted for line in reconciliation.lines} == {
        "ADMIN": D("18731.64"), "OPS": D("34903.93"), "SALES": D("21686.26"), "SERVICE": D("14972.52"), "": D("-90294.35"),
    }


def test_every_role_has_a_general_rule_at_its_own_rate():
    data = load_run(CLEAN)
    roles = [row["role"] for row in read_table(PAY / "roles.csv")]
    general = [r for r in data.rules if not r.filled_fields and r.valid_on(data.settings.period_end)]
    assert len(roles) == 18 and [r.role for r in general] == roles
    assert len({r.rate for r in general}) == 18
    assert {r.role for r in data.rules} | {t.role for t in data.title_map.values()} == set(roles)


# --- seeded exceptions and their review ---------------------------------------

EXPECTED_CODES = {
    3: "P08", 6: "P01", 12: "P06", 16: "P08", 18: "P02", 20: "P08", 22: "P06;P07", 24: "P01", 28: "P04",
    31: "P01;P07", 33: "P01", 35: "P08", 37: "P05;P08", 38: "P07", 39: "P05", 40: "P03", 41: "P02", "E-0987": "P09",
}


def test_exceptions_report_exactly_the_seeded_codes():
    lines = calculate_lines(load_run(EXCEPTIONS))
    assert {line.line_number or line.employee: line.code_text for line in lines if line.codes} == EXPECTED_CODES
    seeded = read_table(EXCEPTIONS / files.SEEDED_CASES)
    assert {row["code"] for row in seeded} == {f"P0{n}" for n in range(1, 10)}
    assert score(lines, seeded) == {"seeded": 21, "caught": 21, "missed": [], "false_alarms": []}


def test_score_reports_missed_and_unseeded_codes():
    seeded = [{"line_number": "3", "employee": "E-1003", "code": "P08"}, {"line_number": "1", "employee": "E-1001", "code": "P01"}]
    result = score(calculate_lines(load_run(EXCEPTIONS)), seeded)
    assert (result["seeded"], result["caught"], result["missed"]) == (2, 1, [("1", "E-1001", "P01")])
    assert ("", "E-0987", "P09") in result["false_alarms"] and len(result["false_alarms"]) == 20


def test_the_exceptions_are_what_the_build_script_writes(tmp_path):
    build_pay_exceptions.build(CLEAN, tmp_path)
    names = [*DATA_FILES, files.SEEDED_CASES]
    assert filecmp.cmpfiles(EXCEPTIONS, tmp_path, names, shallow=False) == (names, [], [])


def test_the_review_closes_some_lines():
    run = PayRun(load_run(EXCEPTIONS))
    run.calculate()
    review = apply_review(run, REVIEW)
    assert [row["status"] for row in review.suggestions] == ["Accepted", "Rejected", "New"]
    assert [(row["line_number"], row["status"]) for row in review.decisions] == [
        ("39", "Counts"), ("28", "Counts"), ("38", "Counts"), ("35", "Refused"), ("20", "Lapsed"),
    ]
    assert "created the run" in review.decisions[3]["note"]
    result = {line.line_number: (line.status, line.pays) for line in run.lines}
    assert result[6] == ("Calculated", D("1489.50"))  # the accepted title: 45.00 x 33.10
    assert result[39] == ("Approved", D("3126.75"))  # 45.00 x 37.40 + 37.50 x 38.50
    assert result[35] == result[20] == ("Open", None)
    assert finish(run).refused == "lines still open: 14"


def test_suggestions_with_other_columns_are_refused(tmp_path):
    text = (REVIEW / files.SUGGESTIONS).read_text(encoding="utf-8")
    (tmp_path / files.SUGGESTIONS).write_text(text.replace("reason", "hours", 1), encoding="utf-8")
    with pytest.raises(LoadError, match="columns must be"):
        apply_review(PayRun(load_run(EXCEPTIONS)), tmp_path)


def test_two_open_lines_are_closed_and_the_run_reconciles():
    data = load_run(CLEAN)
    del data.title_map["hr gen"]
    data.approved.update(approved_file({"E-1001": "2730.00"}))
    run = PayRun(data)
    run.calculate()
    assert [(line.employee, line.code_text) for line in run.open_lines] == [("E-1001", "P08"), ("E-1038", "P01")]
    Suggestion("HR Gen", "HR-OFFICER", "generalist in HR").accept(data, "hr.reviewer", NOW)
    run.approve(run.lines[0], D("2730.75"), "the calculated amount is right", "finance.reviewer", NOW)
    assert finish(run).reconciliation.status == "Reconciled"
    assert run.journal.lines[-1].credit == D("90294.35")


# --- command line -------------------------------------------------------------


def test_cli_run_writes_the_results(tmp_path, capsys):
    assert main(["run", "--data", str(CLEAN), "--out", str(tmp_path)]) == 0
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "Reconciled" and summary["matching_approved"] == 40
    assert summary["reconciliation"] == {"status": "Reconciled", "lines": 5, "differences": 0, "residual": "0.00"}
    assert len(read_table(tmp_path / "journal_lines.csv")) == 5
    assert len(read_table(tmp_path / "lines.csv")) == 40
    lines = json.loads((tmp_path / "lines.json").read_text(encoding="utf-8"))
    assert [step["step"] for step in lines[0]["trace"]] == ["Title", "Rule", "Amount", "Approved file"]
    assert "40 of 40 people to the cent" in capsys.readouterr().out


def test_cli_run_with_open_lines_leaves_no_old_journal_behind(tmp_path, capsys):
    main(["run", "--data", str(CLEAN), "--out", str(tmp_path)])
    assert main(["run", "--data", str(EXCEPTIONS), "--review", str(REVIEW), "--out", str(tmp_path)]) == 1
    assert not (tmp_path / "journal_lines.csv").exists() and not (tmp_path / "reconciliation.csv").exists()
    assert len(read_table(tmp_path / "decisions.csv")) == 5
    output = capsys.readouterr().out
    assert "21 seeded, 21 caught, 0 missed, 0 false alarms" in output and "lines still open: 14" in output


def test_cli_faults_reports_every_fault_as_detected(tmp_path, capsys):
    assert main(["faults", "--data", str(CLEAN), "--out", str(tmp_path)]) == 0
    assert all(row["detected"] == "Yes" for row in read_table(tmp_path / "faults.csv"))
    assert "5 of 5 faults detected" in capsys.readouterr().out


# --- volume scenario ----------------------------------------------------------


@pytest.fixture(scope="module")
def volume_folder(tmp_path_factory):
    folder = tmp_path_factory.mktemp("pay_volume")
    volume.generate(folder)
    return folder


def test_volume_generation_is_deterministic(volume_folder, tmp_path):
    volume.generate(tmp_path)
    for part, names in (("clean", DATA_FILES), ("exceptions", [*DATA_FILES, files.SEEDED_CASES])):
        assert filecmp.cmpfiles(volume_folder / part, tmp_path / part, names, shallow=False) == (names, [], [])


@pytest.mark.parametrize("seed", [1, 7])
def test_another_seed_gives_the_same_outcome(tmp_path, seed):
    volume.generate(tmp_path, seed=seed, employees=300)
    assert finish(PayRun(load_run(tmp_path / "clean"))).reconciliation.status == "Reconciled"
    result = score(calculate_lines(load_run(tmp_path / "exceptions")), read_table(tmp_path / "exceptions" / files.SEEDED_CASES))
    assert result["missed"] == result["false_alarms"] == []


def test_volume_clean_matches_and_reconciles(volume_folder):
    run = PayRun(load_run(volume_folder / "clean"))
    assert finish(run).reconciliation.status == "Reconciled"
    assert len(run.lines) == 2000 and all(line.calculated == line.approved for line in run.lines)


def test_volume_exceptions_match_the_seeded_record(volume_folder):
    seeded = read_table(volume_folder / "exceptions" / files.SEEDED_CASES)
    result = score(calculate_lines(load_run(volume_folder / "exceptions")), seeded)
    assert 90 <= result["seeded"] == result["caught"] <= 120
    assert result["missed"] == result["false_alarms"] == []
    assert {row["code"] for row in seeded} == {f"P0{n}" for n in range(1, 10)}


@pytest.mark.parametrize("fault", FAULTS, ids=lambda f: f.name)
def test_volume_fault_is_detected(volume_folder, fault):
    assert detected(fault, run_with_fault(load_run(volume_folder / "clean"), fault))
