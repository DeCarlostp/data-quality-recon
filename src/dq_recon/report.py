"""Write the results to an Excel workbook: a summary, one tab per rule, then the reconciliation.

Figures are written as plain values, not formulas, so they also show in phone and email previews.
"""

import textwrap
from datetime import date
from io import BytesIO

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE, Cell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from dq_recon.formatting import format_date, format_money, parse_date, parse_money
from dq_recon.period import Period
from dq_recon.recon import (
    BY_AMOUNT_AND_DATE,
    BY_REFERENCE,
    MATCHED,
    MISMATCH,
    NOT_IN_BANK,
    NOT_IN_LEDGER,
    STATUSES,
    Reconciliation,
)
from dq_recon.rules import RULES, Rule, count_by_rule

SUMMARY = "Summary"
RECONCILIATION = "Reconciliation"
SHORT_TAB_NAMES = {  # Excel allows 31 characters in a tab name
    "Account not in chart of accounts": "Account not in chart",
    "Cost centre not valid for account": "Cost centre not valid",
}

TEXT, MONEY, DATE, NUMBER = "text", "money", "date", "number"
NUMBER_FORMATS = {MONEY: '"$"#,##0.00;-"$"#,##0.00', DATE: "dd/mm/yyyy", NUMBER: "#,##0"}

# (column in the table, heading, kind of value)
RULE_COLUMNS = [
    ("reason", "What is wrong", TEXT),
    ("severity", "Severity", TEXT),
    ("row", "File row", NUMBER),
    ("txn_id", "Transaction ID", TEXT),
    ("journal_id", "Journal ID", TEXT),
    ("date", "Date", DATE),
    ("account_code", "Account", TEXT),
    ("cost_centre", "Cost centre", TEXT),
    ("debit", "Debit (AUD)", MONEY),
    ("credit", "Credit (AUD)", MONEY),
    ("description", "Description", TEXT),
    ("reference", "Reference", TEXT),
]
RECON_COLUMNS = [
    ("reason", "Explanation", TEXT),
    ("status", "Result", TEXT),
    ("matched_by", "Matched by", TEXT),
    ("ledger_row", "Ledger file row", NUMBER),
    ("txn_id", "Transaction ID", TEXT),
    ("ledger_date", "Ledger date", DATE),
    ("ledger_amount", "Ledger (AUD)", MONEY),
    ("ledger_reference", "Ledger reference", TEXT),
    ("ledger_description", "Ledger description", TEXT),
    ("bank_row", "Bank file row", NUMBER),
    ("bank_txn_id", "Bank ID", TEXT),
    ("bank_date", "Bank date", DATE),
    ("bank_amount", "Bank (AUD)", MONEY),
    ("bank_reference", "Bank reference", TEXT),
    ("bank_description", "Bank description", TEXT),
    ("difference", "Difference (AUD)", MONEY),
]

BOLD = Font(bold=True)
HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor="1C1C1E")
PASS_FONT = Font(bold=True, color="1E7B34")
FAIL_FONT = Font(bold=True, color="C00000")
WIDEST = 70  # characters; longer text wraps onto more lines
LINE_HEIGHT = 15  # points
TALLEST = 409  # points, Excel's limit


def report_bytes(
    exceptions: pd.DataFrame, recon: Reconciliation, period: Period, cash_account: str
) -> bytes:
    """The finished .xlsx file."""
    file = BytesIO()
    build_workbook(exceptions, recon, period, cash_account).save(file)
    return file.getvalue()


def build_workbook(
    exceptions: pd.DataFrame, recon: Reconciliation, period: Period, cash_account: str
) -> Workbook:
    workbook = Workbook()
    rules = sorted(RULES, key=lambda rule: rule.severity != "error")  # errors before warnings

    summary = workbook.active
    summary.title = SUMMARY
    _write_summary(summary, rules, exceptions, recon, period, cash_account)

    for rule in rules:
        found = exceptions[exceptions["rule"] == rule.name]
        found = found.assign(severity=found["severity"].str.capitalize())
        _write_table(
            workbook.create_sheet(tab_name(rule)), RULE_COLUMNS, found, "No exceptions found."
        )

    # What needs fixing first, then the matched lines as evidence.
    matched = recon.items[recon.items["status"] == MATCHED]
    _write_table(
        workbook.create_sheet(RECONCILIATION),
        RECON_COLUMNS,
        pd.concat([recon.exceptions, matched]),
        "No cash entries or bank lines.",
    )
    return workbook


def tab_name(rule: Rule) -> str:
    return SHORT_TAB_NAMES.get(rule.name, rule.name)


def _write_summary(
    sheet: Worksheet,
    rules: list[Rule],
    exceptions: pd.DataFrame,
    recon: Reconciliation,
    period: Period,
    cash_account: str,
) -> None:
    next_row = 1

    def add(*values: object, kind: str = NUMBER, font: Font | None = None) -> None:
        """Write one row. `kind` applies to the second column, where the figures are."""
        nonlocal next_row
        for column, value in enumerate(values, start=1):
            cell = sheet.cell(next_row, column)
            _write(cell, value, kind if column == 2 else TEXT)
            if column == 2:
                cell.alignment = Alignment(horizontal="right", vertical="top")
            if font:
                cell.font = font
        next_row += 1

    def heading(*names: str) -> None:
        nonlocal next_row
        next_row += 1  # a blank row above
        add(*names, kind=TEXT)
        _style_header(sheet, next_row - 1, len(names))

    add("Ledger check and bank reconciliation", font=Font(bold=True, size=14))
    sheet.row_dimensions[1].height = 22
    sheet.freeze_panes = "A2"
    add("Run date", period.today, kind=DATE)
    add("Reporting period start", period.start, kind=DATE)
    add("Reporting period end", period.end, kind=DATE)
    add("Cash account reconciled", cash_account, kind=TEXT)

    heading("Data quality rule", "Exceptions", "Severity", "What it checks")
    counts = count_by_rule(exceptions)
    for rule in rules:
        add(rule.name, counts[rule.name], rule.severity.capitalize(), rule.description)
    add("Total exceptions", len(exceptions), font=BOLD)

    heading("Bank reconciliation", "Lines", "", "What it means")
    lines, matched_by = recon.counts(), recon.matched_by()
    add("Matched by reference", matched_by[BY_REFERENCE])
    add("Matched by amount and date", matched_by[BY_AMOUNT_AND_DATE])
    add("Total matched", lines[MATCHED], "", STATUSES[MATCHED], font=BOLD)
    for status in (MISMATCH, NOT_IN_BANK, NOT_IN_LEDGER):
        add(status, lines[status], "", STATUSES[status])

    heading("Totals check", "Amount (AUD)")
    for label, amount in recon.totals.steps():
        add(label, amount, kind=MONEY)
    for cell in sheet[next_row - 1]:  # the unexplained difference
        cell.font = BOLD
    passed = recon.totals.reconciles
    add("Result", "PASS" if passed else "FAIL", kind=TEXT, font=PASS_FONT if passed else FAIL_FONT)
    if not passed:
        sheet.cell(next_row - 1, 4, recon.totals.verdict)

    _fit(sheet, skip_row=1)


def _write_table(
    sheet: Worksheet, columns: list[tuple[str, str, str]], table: pd.DataFrame, if_empty: str
) -> None:
    for number, (_, heading, _) in enumerate(columns, start=1):
        sheet.cell(1, number, heading)
    _style_header(sheet, 1, len(columns))
    sheet.freeze_panes = "A2"

    names = [name for name, _, _ in columns]
    for row, values in enumerate(table[names].itertuples(index=False, name=None), start=2):
        for number, (value, (_, _, kind)) in enumerate(zip(values, columns, strict=True), start=1):
            _write(sheet.cell(row, number), value, kind)
    if table.empty:
        sheet.cell(2, 1, if_empty)
    else:
        sheet.auto_filter.ref = sheet.dimensions
    _fit(sheet)


def _write(cell: Cell, value: object, kind: str) -> None:
    """Text that cannot be read as money or a date is written as it is."""
    if value is None or value == "":
        return
    if isinstance(value, str):
        if kind == MONEY:
            value = _or_original(parse_money(value), value)
        elif kind == DATE:
            value = _or_original(parse_date(value), value)
    if isinstance(value, date) and value.year < 1900:  # Excel dates start in 1900
        value = format_date(value)

    if isinstance(value, str):
        cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
        cell.data_type = "s"  # or text from the file starting with "=" would run as a formula
    else:
        cell.value = value
        cell.number_format = NUMBER_FORMATS[kind]


def _or_original(parsed: object, original: str) -> object:
    return original if parsed is None else parsed


def _style_header(sheet: Worksheet, row: int, columns: int) -> None:
    for number in range(1, columns + 1):
        cell = sheet.cell(row, number)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL


def _fit(sheet: Worksheet, skip_row: int | None = None) -> None:
    """Set column widths and row heights so that nothing is cut off."""
    lines: dict[int, int] = {}
    for number, column in enumerate(sheet.iter_cols(), start=1):
        cells = [cell for cell in column if cell.value is not None and cell.row != skip_row]
        longest = max((len(_shown(cell)) for cell in cells), default=0)
        # The extra 4 leave room for bold text and the filter button.
        sheet.column_dimensions[get_column_letter(number)].width = min(longest, WIDEST) + 4
        for cell in cells:
            needed = len(textwrap.wrap(_shown(cell), WIDEST))
            lines[cell.row] = max(lines.get(cell.row, 1), needed)
            if cell.alignment.horizontal is None:
                cell.alignment = Alignment(wrap_text=needed > 1, vertical="top")
    for row, count in lines.items():
        if count > 1:
            sheet.row_dimensions[row].height = min(count * LINE_HEIGHT, TALLEST)

    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToHeight = 0  # as many pages long as needed, one page wide
    sheet.sheet_properties.pageSetUpPr.fitToPage = True


def _shown(cell: Cell) -> str:
    """The text a reader sees in the cell."""
    if isinstance(cell.value, date):
        return format_date(cell.value)
    if cell.number_format == NUMBER_FORMATS[MONEY]:
        return format_money(cell.value)
    return str(cell.value)
