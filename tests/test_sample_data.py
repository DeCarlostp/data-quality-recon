from collections import defaultdict
from decimal import Decimal

import generate_sample
from conftest import SAMPLE_DIR


def test_committed_files_match_the_generator(tmp_path):
    generate_sample.write(generate_sample.generate(), tmp_path)
    names = sorted(path.name for path in tmp_path.iterdir())
    assert names == sorted(path.name for path in SAMPLE_DIR.iterdir() if path.name[0] != ".")
    for name in names:
        assert (tmp_path / name).read_bytes() == (SAMPLE_DIR / name).read_bytes(), name


def test_clean_journals_balance_before_errors_are_added():
    ledger, _ = generate_sample.build_clean(generate_sample.random.Random(generate_sample.SEED))
    totals = defaultdict(Decimal)
    for line in ledger:
        totals[line["journal_id"]] += Decimal(line["debit"] or 0) - Decimal(line["credit"] or 0)
    assert set(totals.values()) == {Decimal(0)}


def test_clean_bank_agrees_with_ledger_cash_lines():
    ledger, bank = generate_sample.build_clean(generate_sample.random.Random(generate_sample.SEED))
    cash = [
        Decimal(line["debit"] or 0) - Decimal(line["credit"] or 0)
        for line in ledger
        if line["account_code"] == generate_sample.CASH
    ]
    assert sorted(cash) == sorted(Decimal(line["amount"]) for line in bank)
