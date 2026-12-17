import generate_sample
import pytest
from conftest import SAMPLE_DIR
from openpyxl import load_workbook

from dq_recon.cli import main
from dq_recon.rules import RULES


def test_prints_a_count_for_each_rule(capsys):
    assert main([str(SAMPLE_DIR)]) == 0
    output = capsys.readouterr().out.splitlines()
    seeded = [error.rule for error in generate_sample.generate().seeded]
    for rule in RULES:
        line = next(line for line in output if line.startswith(rule.name))
        assert line.split()[-1] == str(seeded.count(rule.name))


def test_missing_folder_gives_a_clear_error(tmp_path, capsys):
    assert main([str(tmp_path)]) == 2
    assert "Could not open the general ledger file" in capsys.readouterr().err


def test_prints_the_reconciliation(capsys):
    assert main([str(SAMPLE_DIR)]) == 0
    output = capsys.readouterr().out
    lines = output.splitlines()
    seeded = [item.status for item in generate_sample.generate().seeded_recon]
    for status in set(seeded):
        line = next(line for line in lines if line.startswith(status))
        assert line.split()[-1] == str(seeded.count(status))
    assert "Reporting period: 01/07/2025 to 30/06/2026" in output
    assert "The totals reconcile" in output


@pytest.mark.parametrize(
    ("options", "message"),
    [
        (["--from", "01/07/2026", "--to", "01/07/2025"], "starts after it ends"),
        (["--cash-account", "9999"], "9999 is not in the chart"),
    ],
)
def test_bad_options_give_a_clear_error(options, message, capsys):
    assert main([str(SAMPLE_DIR), *options]) == 2
    assert message in capsys.readouterr().err


def test_out_writes_the_excel_report(tmp_path, capsys):
    path = tmp_path / "report.xlsx"
    assert main([str(SAMPLE_DIR), "--out", str(path)]) == 0
    assert f"Excel report written to {path}" in capsys.readouterr().out
    workbook = load_workbook(path)
    assert workbook.sheetnames[0] == "Summary"
    assert workbook.sheetnames[-1] == "Reconciliation"


def test_out_to_a_bad_path_gives_a_clear_error(tmp_path, capsys):
    assert main([str(SAMPLE_DIR), "--out", str(tmp_path / "missing" / "report.xlsx")]) == 2
    assert "Could not write" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main([str(SAMPLE_DIR), "--out", "report.csv"])
    assert "should end in .xlsx" in capsys.readouterr().err
