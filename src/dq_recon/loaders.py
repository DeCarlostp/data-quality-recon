"""Read finance CSV files into clean text tables.

Every value stays as text. That keeps codes like "0410" intact and lets the rules
report exactly what was in the file.
"""

from io import BytesIO
from pathlib import Path
from typing import BinaryIO

import pandas as pd

LEDGER_COLUMNS = [
    "txn_id",
    "journal_id",
    "date",
    "account_code",
    "cost_centre",
    "debit",
    "credit",
    "description",
]
CHART_COLUMNS = ["account_code", "account_name", "account_type"]

LEDGER_FILE = "general_ledger.csv"
CHART_FILE = "chart_of_accounts.csv"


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
