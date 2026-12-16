import generate_sample
from conftest import SAMPLE_DIR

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
