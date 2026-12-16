"""Reconcile the ledger's cash account to the bank statement.

The matching and the totals are in sql/reconcile.sql. This module prepares the two inputs,
runs the SQL and describes the results in plain English.
"""

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import duckdb
import pandas as pd

from dq_recon.formatting import format_date, format_money, parse_date, parse_money

# Business days, Monday to Friday.
REFERENCE_WINDOW_DAYS = 10  # when the reference is the same
WINDOW_DAYS = 3  # when matching on amount alone
SQL = Path(__file__).parent / "sql" / "reconcile.sql"

MATCHED = "Matched"
MISMATCH = "Amount mismatch"
NOT_IN_BANK = "Missing from bank"
NOT_IN_LEDGER = "Missing from ledger"
BY_REFERENCE = "Reference"
BY_AMOUNT_AND_DATE = "Amount and date"
STATUSES = {
    MATCHED: f"Same reference and amount within {REFERENCE_WINDOW_DAYS} business days, or the same "
    f"amount within {WINDOW_DAYS} business days.",
    MISMATCH: f"Same reference within {REFERENCE_WINDOW_DAYS} business days, but different amounts.",
    NOT_IN_BANK: "In the ledger, but not found on the bank statement.",
    NOT_IN_LEDGER: "On the bank statement, but not found in the ledger.",
}


@dataclass(frozen=True)
class Totals:
    opening: Decimal
    ledger_movements: Decimal
    ledger_closing: Decimal
    missing_from_bank: Decimal
    missing_from_ledger: Decimal
    mismatch_difference: Decimal
    adjusted_closing: Decimal
    bank_movements: Decimal
    bank_closing: Decimal

    @property
    def difference(self) -> Decimal:
        """What is left unexplained. Zero when opening + movements = closing."""
        return self.bank_closing - self.adjusted_closing

    @property
    def reconciles(self) -> bool:
        return self.difference == 0

    @property
    def verdict(self) -> str:
        if self.reconciles:
            return "The totals reconcile: opening + movements = closing."
        return (
            f"The totals do not reconcile: {format_money(self.difference)} is unexplained. "
            "The bank statement's own lines do not add up to its closing balance, "
            "so check it for missing or changed lines."
        )

    def steps(self) -> list[tuple[str, Decimal]]:
        """The calculation line by line, for showing to a reader."""
        return [
            ("Opening balance (bank statement)", self.opening),
            ("Add: cash movements in the ledger", self.ledger_movements),
            ("Closing balance per ledger", self.ledger_closing),
            ("Remove: ledger items missing from the bank", -self.missing_from_bank),
            ("Add: bank items missing from the ledger", self.missing_from_ledger),
            ("Adjust: amount mismatches (bank less ledger)", self.mismatch_difference),
            ("Adjusted closing balance", self.adjusted_closing),
            ("Closing balance (bank statement)", self.bank_closing),
            ("Unexplained difference", self.difference),
        ]


@dataclass(frozen=True)
class Reconciliation:
    items: pd.DataFrame  # every match and exception, with a plain-English `reason`
    totals: Totals

    @property
    def exceptions(self) -> pd.DataFrame:
        return self.items[self.items["status"] != MATCHED]

    def counts(self) -> dict[str, int]:
        return {status: int((self.items["status"] == status).sum()) for status in STATUSES}

    def matched_by(self) -> dict[str, int]:
        """How many of the matched lines were found each way."""
        methods = self.items.loc[self.items["status"] == MATCHED, "matched_by"]
        return {
            method: int((methods == method).sum()) for method in (BY_REFERENCE, BY_AMOUNT_AND_DATE)
        }


def find_cash_account(chart: pd.DataFrame) -> str | None:
    """The first asset account with "cash" or "bank" in its name."""
    is_asset = chart["account_type"].str.lower().isin(["asset", "assets"])
    is_cash = chart["account_name"].str.contains("cash|bank", case=False)
    codes = chart.loc[is_asset & is_cash, "account_code"]
    return None if codes.empty else codes.iloc[0]


def reconcile(
    ledger: pd.DataFrame, bank: pd.DataFrame, cash_account: str, window_days: int = WINDOW_DAYS
) -> Reconciliation:
    with duckdb.connect() as connection:
        connection.execute(f"SET VARIABLE reference_window_days = {REFERENCE_WINDOW_DAYS}")
        connection.execute(f"SET VARIABLE window_days = {int(window_days)}")
        connection.register("ledger_input", _ledger_input(ledger, cash_account))
        connection.register("bank_input", _bank_input(bank))
        connection.execute(SQL.read_text(encoding="utf-8"))

        found = connection.execute(
            "SELECT * FROM recon_items ORDER BY coalesce(ledger_date, bank_date), ledger_row, "
            "bank_row"
        )
        columns = [column[0] for column in found.description]
        # Built from rows, not .df(), which would turn exact decimals into floats.
        items = pd.DataFrame(found.fetchall(), columns=columns, dtype=object)
        totals = Totals(*connection.execute("SELECT * FROM recon_totals").fetchone())

    reasons = [_reason(item) for item in items.to_dict("records")]
    return Reconciliation(items.assign(reason=reasons), totals)


def _ledger_input(ledger: pd.DataFrame, cash_account: str) -> pd.DataFrame:
    cash = ledger[ledger["account_code"] == cash_account]
    amounts = [
        _cash_amount(debit, credit)
        for debit, credit in zip(cash["debit"], cash["credit"], strict=True)
    ]
    return pd.DataFrame(
        {
            "ledger_row": cash["row"].astype(str).tolist(),
            "txn_id": cash["txn_id"].tolist(),
            "ledger_date": [_iso(text) for text in cash["date"]],
            "ledger_description": cash["description"].tolist(),
            "ledger_reference": cash["reference"].tolist(),
            "amount": amounts,
        },
        dtype="str",
    )


def _bank_input(bank: pd.DataFrame) -> pd.DataFrame:
    days = [parse_date(text) for text in bank["date"]]
    if days[0] > days[-1]:  # many banks export the newest line first
        bank = bank.iloc[::-1]
    return pd.DataFrame(
        {
            "line_number": [str(number) for number in range(1, len(bank) + 1)],
            "bank_row": bank["row"].astype(str).tolist(),
            "bank_txn_id": bank["bank_txn_id"].tolist(),
            "bank_date": [_iso(text) for text in bank["date"]],
            "bank_description": bank["description"].tolist(),
            "bank_reference": bank["reference"].tolist(),
            "amount": [f"{parse_money(text):f}" for text in bank["amount"]],
            "balance": [f"{parse_money(text):f}" for text in bank["balance"]],
        },
        dtype="str",
    )


def _cash_amount(debit: str, credit: str) -> str | None:
    """Money in is positive. None if there is no amount or it cannot be read."""
    sides = [parse_money(text or "0") for text in (debit, credit)]
    if None in sides or (debit == "" and credit == ""):
        return None
    return f"{sides[0] - sides[1]:f}"


def _iso(text: str) -> str | None:
    day = parse_date(text)
    return day.isoformat() if day else None


def _reason(item: dict) -> str:
    ledger_amount = format_money(item["ledger_amount"])
    bank_amount = format_money(item["bank_amount"])
    if item["status"] == MATCHED:
        if item["matched_by"] == BY_REFERENCE:
            return (
                "Same reference and amount, and the dates are within "
                f"{REFERENCE_WINDOW_DAYS} business days."
            )
        return f"Same amount, and the dates are within {WINDOW_DAYS} business days."
    if item["status"] == MISMATCH:
        return (
            f"Reference {item['ledger_reference']}: the ledger has {ledger_amount} but the bank "
            f"has {bank_amount}, "
            f"a difference of {format_money(abs(item['difference']))}."
        )
    if item["status"] == NOT_IN_LEDGER:
        return (
            f"The bank shows {bank_amount} on {format_date(item['bank_date'])}, "
            "but no ledger cash entry matches it."
        )
    if item["ledger_amount"] is None:
        return "This ledger cash entry has no readable amount, so it cannot be matched."
    if item["ledger_date"] is None:
        return f"The ledger has {ledger_amount} with no readable date, so it cannot be matched."
    return (
        f"The ledger has {ledger_amount} on {format_date(item['ledger_date'])}, "
        "but no bank line matches it."
    )
