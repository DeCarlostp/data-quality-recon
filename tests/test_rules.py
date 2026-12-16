import generate_sample
import pytest

from dq_recon.rules import EXCEPTION_COLUMNS, RULES, count_by_rule, run_rules

SEEDED = generate_sample.generate().seeded


@pytest.mark.parametrize("rule", RULES, ids=lambda rule: rule.name)
def test_rule_finds_exactly_its_seeded_errors(rule, ledger, chart):
    expected = [(error.row, error.txn_id) for error in SEEDED if error.rule == rule.name]
    assert expected, "no errors seeded for this rule"
    found = rule.check(ledger, chart)
    assert sorted(zip(found["row"], found["txn_id"], strict=True)) == sorted(expected)
    assert found["reason"].str.len().gt(0).all()


def test_run_rules_labels_every_exception(ledger, chart):
    exceptions = run_rules(ledger, chart)
    assert list(exceptions.columns) == EXCEPTION_COLUMNS
    assert len(exceptions) == len(SEEDED)
    assert set(exceptions["severity"]) <= {"error", "warning"}


def test_clean_ledger_has_no_exceptions(ledger, chart):
    clean = ledger[~ledger["row"].isin([error.row for error in SEEDED])]
    exceptions = run_rules(clean, chart)
    assert exceptions.empty
    assert list(count_by_rule(exceptions).values()) == [0, 0, 0]


def test_empty_ledger_has_no_exceptions(ledger, chart):
    assert run_rules(ledger.head(0), chart).empty


def test_reasons_are_specific(ledger, chart):
    reasons = " ".join(run_rules(ledger, chart)["reason"])
    assert "Missing date, cost centre." in reasons
    assert "Missing amount (no debit or credit)." in reasons
    assert "Every detail matches" in reasons
    assert "The details differ" in reasons
    assert "Account code 9999 is not in the chart of accounts." in reasons
