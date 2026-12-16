from dataclasses import replace
from datetime import date

import generate_sample
import pandas as pd
import pytest

from dq_recon.loaders import LEDGER_COLUMNS, LEDGER_FILE, load_ledger
from dq_recon.rules import EXCEPTION_COLUMNS, RULES, count_by_rule, run_rules

SEEDED = generate_sample.generate().seeded


@pytest.mark.parametrize("rule", RULES, ids=lambda rule: rule.name)
def test_rule_finds_exactly_its_seeded_errors(rule, ledger, chart, period):
    expected = [(error.row, error.txn_id) for error in SEEDED if error.rule == rule.name]
    assert expected, "no errors seeded for this rule"
    found = rule.check(ledger, chart, period)
    assert sorted(zip(found["row"], found["txn_id"], strict=True)) == sorted(expected)
    assert found["reason"].str.len().gt(0).all()


def test_run_rules_labels_every_exception(ledger, chart, period):
    exceptions = run_rules(ledger, chart, period)
    assert list(exceptions.columns) == EXCEPTION_COLUMNS
    assert len(exceptions) == len(SEEDED)
    assert set(exceptions["severity"]) <= {"error", "warning"}


def test_clean_ledger_has_no_exceptions(tmp_path, chart, period):
    rng = generate_sample.random.Random(generate_sample.SEED)
    generate_sample.write(
        generate_sample.SampleData(*generate_sample.build_clean(rng), [], []), tmp_path
    )
    exceptions = run_rules(load_ledger(tmp_path / LEDGER_FILE), chart, period)
    assert exceptions.empty
    assert set(count_by_rule(exceptions).values()) == {0}


def test_empty_ledger_has_no_exceptions(ledger, chart, period):
    assert run_rules(ledger.head(0), chart, period).empty


def test_reasons_are_specific(ledger, chart, period):
    reasons = " ".join(run_rules(ledger, chart, period)["reason"])
    assert "Missing date, cost centre." in reasons
    assert "Missing amount (no debit or credit)." in reasons
    assert "Every detail matches" in reasons
    assert "The details differ" in reasons
    assert "Account code 9999 is not in the chart of accounts." in reasons
    assert "outside the reporting period (01/07/2025 to 30/06/2026)" in reasons
    assert "Enter it as a positive credit instead." in reasons
    assert "Account 4000 cannot use cost centre CC200. Allowed: CC100." in reasons


def line(**values):
    blank = dict.fromkeys(LEDGER_COLUMNS, "")
    return pd.DataFrame([{"row": 2, **blank, **values}])


def found_by(name, ledger, chart, period):
    rule = next(rule for rule in RULES if rule.name == name)
    return list(rule.check(ledger, chart, period)["reason"])


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("01/07/2025", None),
        ("2025-12-01", None),
        ("30/06/2025", "outside the reporting period"),
        ("01/07/2026", "outside the reporting period"),
        ("02/12/2025", "in the future"),
        ("31/02/2026", "cannot be read"),
        ("", None),
    ],
)
def test_dates(text, problem, chart, period):
    period = replace(period, today=date(2025, 12, 1))
    reasons = found_by("Date outside reporting period", line(date=text), chart, period)
    assert [problem in reason for reason in reasons] == ([True] if problem else [])


@pytest.mark.parametrize(
    ("debit", "credit", "problem"),
    [
        ("5.00", "", None),
        ("$1,000.00", "0.00", None),
        ("0.00", "0.00", "zero"),
        ("", "-5.00", "negative"),
        ("abc", "", "cannot be read"),
        ("NaN", "", "cannot be read"),
        ("", "", None),
    ],
)
def test_amounts(debit, credit, problem, chart, period):
    ledger = line(debit=debit, credit=credit)
    reasons = found_by("Negative or zero amount", ledger, chart, period)
    assert [problem in reason for reason in reasons] == ([True] if problem else [])


def test_blank_cost_centre_list_allows_any(chart, period):
    ledger = line(account_code="4000", cost_centre="CC999")
    name = "Cost centre not valid for account"
    assert len(found_by(name, ledger, chart, period)) == 1
    assert found_by(name, ledger, chart.assign(cost_centres=""), period) == []
