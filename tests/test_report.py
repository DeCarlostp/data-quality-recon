from collections import Counter
from datetime import datetime
from decimal import Decimal
from io import BytesIO

import generate_sample
import pytest
from openpyxl import load_workbook

from dq_recon.recon import MATCHED, reconcile
from dq_recon.report import RECON_COLUMNS, RULE_COLUMNS, build_workbook, report_bytes, tab_name
from dq_recon.rules import RULES, run_rules

SAMPLE = generate_sample.generate()


@pytest.fixture
def recon(ledger, bank):
    return reconcile(ledger, bank, "1000")


@pytest.fixture
def workbook(ledger, chart, period, recon):
    """The sample report, saved and opened again as a reader would see it."""
    file = report_bytes(run_rules(ledger, chart, period), recon, period, "1000")
    return load_workbook(BytesIO(file))


def summary_values(workbook):
    return {row[0]: row[1] for row in workbook["Summary"].iter_rows(values_only=True) if row[0]}


def data_rows(sheet):
    return list(sheet.iter_rows(min_row=2, values_only=True))


def test_tabs_are_summary_then_rules_then_reconciliation(workbook):
    assert workbook.sheetnames == [
        "Summary",
        "Missing required fields",
        "Duplicate transaction ID",
        "Account not in chart",
        "Journal does not balance",
        "Date outside reporting period",
        "Negative or zero amount",
        "Cost centre not valid",
        "Reconciliation",
    ]
    assert all(len(name) <= 31 for name in workbook.sheetnames)


def test_summary_counts_match_the_sample(workbook):
    values = summary_values(workbook)
    seeded = Counter(error.rule for error in SAMPLE.seeded)
    assert {rule.name: values[rule.name] for rule in RULES} == seeded
    assert values["Total exceptions"] == 40
    assert values["Matched by reference"] == 114
    assert values["Matched by amount and date"] == 40
    assert values["Total matched"] == 154
    seeded_recon = Counter(item.status for item in SAMPLE.seeded_recon)
    assert {status: values[status] for status in seeded_recon} == seeded_recon


def test_summary_shows_dates_and_severity(workbook, period):
    values = summary_values(workbook)
    assert values["Run date"].date() == period.today
    assert values["Reporting period start"].date() == period.start
    assert values["Reporting period end"].date() == period.end
    assert workbook["Summary"]["B2"].number_format == "dd/mm/yyyy"
    rows = workbook["Summary"].iter_rows(values_only=True)
    severities = [row[2] for row in rows if row[2] in ("Error", "Warning")]
    assert severities == ["Error"] * 6 + ["Warning"]


def test_summary_ends_with_the_full_totals_check(workbook, recon):
    rows = [row[:2] for row in workbook["Summary"].iter_rows(values_only=True)]
    steps = recon.totals.steps()
    shown = rows[-len(steps) - 1 : -1]
    assert [(label, Decimal(str(amount))) for label, amount in shown] == steps
    assert rows[-2] == ("Unexplained difference", 0)
    assert rows[-1] == ("Result", "PASS")


def test_lost_bank_line_is_a_fail(ledger, bank, chart, period):
    recon = reconcile(ledger, bank.drop(index=10), "1000")
    workbook = build_workbook(run_rules(ledger, chart, period), recon, period, "1000")
    values = summary_values(workbook)
    assert values["Result"] == "FAIL"
    assert values["Unexplained difference"] == Decimal(bank["amount"].iloc[10])


@pytest.mark.parametrize("rule", RULES, ids=lambda rule: rule.name)
def test_rule_tab_lists_its_exceptions(rule, workbook):
    rows = data_rows(workbook[tab_name(rule)])
    assert sorted(row[2] for row in rows) == sorted(
        error.row for error in SAMPLE.seeded if error.rule == rule.name
    )
    assert all(row[0] for row in rows)


def test_reconciliation_tab_lists_problems_before_matches(workbook):
    statuses = [row[1] for row in data_rows(workbook["Reconciliation"])]
    assert len(statuses) == 10 + 154
    assert MATCHED not in statuses[:10]
    assert set(statuses[10:]) == {MATCHED}


def test_headers_formats_and_widths(workbook):
    for sheet in workbook.worksheets[1:]:
        columns = RECON_COLUMNS if sheet.title == "Reconciliation" else RULE_COLUMNS
        assert [cell.value for cell in sheet[1]] == [heading for _, heading, _ in columns]
        assert all(cell.font.bold for cell in sheet[1])
        assert sheet.freeze_panes == "A2"
        for column in sheet.iter_cols():
            width = sheet.column_dimensions[column[0].column_letter].width
            for cell in column:
                if isinstance(cell.value, str):
                    assert len(cell.value) < width or cell.alignment.wrap_text
                elif isinstance(cell.value, datetime):
                    assert cell.number_format == "dd/mm/yyyy"
                elif cell.value is not None and "(AUD)" in column[0].value:
                    assert cell.number_format == '"$"#,##0.00;-"$"#,##0.00'


def test_text_from_the_file_is_never_run_or_rejected(ledger, chart, period, recon):
    """Formulas stay as text, control characters are dropped, odd dates and amounts are kept."""
    ledger = ledger.head(1).assign(
        cost_centre="", description="=1+1", reference="A\x07B", date="01/07/0025", debit="abc"
    )
    file = report_bytes(run_rules(ledger, chart, period), recon, period, "1000")
    sheet = load_workbook(BytesIO(file))["Missing required fields"]
    cells = {heading.value: cell for heading, cell in zip(sheet[1], sheet[2], strict=True)}
    assert cells["Description"].value == "=1+1"
    assert cells["Description"].data_type == "s"
    assert cells["Reference"].value == "AB"
    assert cells["Date"].value == "01/07/0025"
    assert cells["Debit (AUD)"].value == "abc"


def test_rule_with_no_exceptions_says_so(ledger, chart, period, recon):
    workbook = build_workbook(run_rules(ledger.head(0), chart, period), recon, period, "1000")
    for rule in RULES:
        assert workbook[tab_name(rule)]["A2"].value == "No exceptions found."
    assert summary_values(workbook)["Total exceptions"] == 0
