"""Read finance CSV files into clean text tables.

Every value stays as text. That keeps codes like "0410" intact and lets the rules
report exactly what was in the file.
"""

from io import BytesIO
from pathlib import Path
from typing import BinaryIO

import pandas as pd

from dq_recon.formatting import parse_date, parse_money

LEDGER_COLUMNS = [
    "txn_id",
    "journal_id",
    "date",
    "account_code",
    "cost_centre",
    "debit",
    "credit",
    "description",
    "reference",  # EFT or invoice reference. Can be blank.
]
# cost_centres lists the cost centres an account can use, separated by ";". Blank means any.
CHART_COLUMNS = ["account_code", "account_name", "account_type", "cost_centres"]
BANK_COLUMNS = ["bank_txn_id", "date", "description", "amount", "balance", "reference"]

LEDGER_FILE = "general_ledger.csv"
CHART_FILE = "chart_of_accounts.csv"
BANK_FILE = "bank_statement.csv"


class LoadError(Exception):
    """The file cannot be checked. The message is safe to show to a user."""


def load_ledger(source: Path | BinaryIO) -> pd.DataFrame:
    return _load(source, LEDGER_COLUMNS, "general ledger")


def load_chart(source: Path | BinaryIO) -> pd.DataFrame:
    chart = _load(source, CHART_COLUMNS, "chart of accounts")
    if chart.empty:
        # Otherwise every ledger row would be reported as an unknown account.
        raise LoadError("The chart of accounts file has no accounts in it.")
    return chart


def load_bank(source: Path | BinaryIO) -> pd.DataFrame:
    """Every line must be readable: skipping one would make the totals wrong."""
    bank = _load(source, BANK_COLUMNS, "bank statement")
    if bank.empty:
        raise LoadError("The bank statement file has no lines in it.")
    for column, parse in [("date", parse_date), ("amount", parse_money), ("balance", parse_money)]:
        for row, text in zip(bank["row"], bank[column], strict=True):
            if parse(text) is None:
                problem = f'"{text}" cannot be read' if text else "is blank"
                raise LoadError(f"Bank statement row {row}: the {column} {problem}.")
    return bank


def _load(source: Path | BinaryIO, required: list[str], label: str) -> pd.DataFrame:
    """Load a CSV and add `row`, the row number a user sees when opening it in Excel."""
    try:
        raw = source.read_bytes() if isinstance(source, Path) else source.read()
    except OSError as exc:
        raise LoadError(f"Could not open the {label} file: {source}") from exc

    options = {"dtype": str, "keep_default_na": False, "skip_blank_lines": False}
    try:
        try:
            table = pd.read_csv(BytesIO(raw), encoding="utf-8-sig", index_col=False, **options)
        except UnicodeDecodeError:  # Excel on Windows often saves CSVs in this older encoding
            table = pd.read_csv(BytesIO(raw), encoding="cp1252", index_col=False, **options)
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError) as exc:
        raise LoadError(f"The {label} file could not be read as a CSV.") from exc

    table.columns = [str(name).strip().lower() for name in table.columns]
    missing = [name for name in required if name not in table.columns]
    if missing:
        raise LoadError(f"The {label} file is missing these columns: {', '.join(missing)}.")

    table = table[required].fillna("").apply(lambda column: column.str.strip())
    table.insert(0, "row", range(2, len(table) + 2))  # row 1 is the header
    has_content = (table[required] != "").any(axis=1)
    return table[has_content].reset_index(drop=True)
