"""Data quality rules.

Each check is a small pure function: tables in, problem rows out. A problem row is the
original ledger row plus a plain-English `reason`.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

import pandas as pd

from dq_recon.formatting import format_date, format_money, parse_date, parse_money
from dq_recon.loaders import LEDGER_COLUMNS
from dq_recon.period import Period

EXCEPTION_COLUMNS = ["rule", "severity", "row", *LEDGER_COLUMNS, "reason"]

# Debit and credit are handled separately: a ledger line needs one of them, not both.
REQUIRED_FIELDS = {
    "txn_id": "transaction ID",
    "journal_id": "journal ID",
    "date": "date",
    "account_code": "account code",
    "cost_centre": "cost centre",
    "description": "description",
}


@dataclass(frozen=True)
class Rule:
    name: str
    description: str
    severity: Literal["error", "warning"]
    check: Callable[[pd.DataFrame, pd.DataFrame, Period], pd.DataFrame]


def check_required_fields(
    ledger: pd.DataFrame, chart: pd.DataFrame, period: Period
) -> pd.DataFrame:
    def reason(line: pd.Series) -> str:
        missing = [label for field, label in REQUIRED_FIELDS.items() if line[field] == ""]
        if line["debit"] == "" and line["credit"] == "":
            missing.append("amount (no debit or credit)")
        return f"Missing {', '.join(missing)}." if missing else ""

    return _with_reasons(ledger, [reason(line) for _, line in ledger.iterrows()])


def check_duplicate_txn_id(
    ledger: pd.DataFrame, chart: pd.DataFrame, period: Period
) -> pd.DataFrame:
    """Flag the second and later uses of an ID, pointing back to the first."""
    with_id = ledger[ledger["txn_id"] != ""]
    first_use = with_id.drop_duplicates("txn_id").set_index("txn_id")
    repeats = with_id[with_id.duplicated("txn_id")]

    def reason(line: pd.Series) -> str:
        first = first_use.loc[line["txn_id"]]
        other_fields = [name for name in LEDGER_COLUMNS if name != "txn_id"]
        if all(line[name] == first[name] for name in other_fields):
            detail = "Every detail matches, so it may have been entered twice."
        else:
            detail = "The details differ, so one of them may have the wrong ID."
        return f"Transaction ID {line['txn_id']} is already used on row {first['row']}. {detail}"

    return repeats.assign(reason=[reason(line) for _, line in repeats.iterrows()])


def check_unknown_account(
    ledger: pd.DataFrame, chart: pd.DataFrame, period: Period
) -> pd.DataFrame:
    """Blank codes are left to the required fields rule, so a row is not reported twice."""
    code = ledger["account_code"]
    unknown = ledger[(code != "") & ~code.isin(chart["account_code"])]
    return unknown.assign(
        reason=[
            f"Account code {code} is not in the chart of accounts."
            for code in unknown["account_code"]
        ]
    )


def check_unbalanced_journal(
    ledger: pd.DataFrame, chart: pd.DataFrame, period: Period
) -> pd.DataFrame:
    """One problem per journal, shown on its first line. Amounts that are blank or cannot be
    read count as zero here; other rules report them."""
    reasons = pd.Series("", ledger.index, dtype=str)
    for journal_id, lines in ledger[ledger["journal_id"] != ""].groupby("journal_id"):
        debits, credits = (
            sum((parse_money(text) or Decimal(0) for text in lines[side]), Decimal(0))
            for side in ("debit", "credit")
        )
        if debits != credits:
            reasons[lines.index[0]] = (
                f"Journal {journal_id} does not balance: debits {format_money(debits)}, "
                f"credits {format_money(credits)}, "
                f"difference {format_money(abs(debits - credits))}."
            )
    return _with_reasons(ledger, reasons)


def check_date_in_period(ledger: pd.DataFrame, chart: pd.DataFrame, period: Period) -> pd.DataFrame:
    """Blank dates are left to the required fields rule."""

    def reason(text: str) -> str:
        if text == "":
            return ""
        day = parse_date(text)
        if day is None:
            return f'Date "{text}" cannot be read. Use DD/MM/YYYY.'
        if not period.start <= day <= period.end:
            return (
                f"Date {format_date(day)} is outside the reporting period "
                f"({format_date(period.start)} to {format_date(period.end)})."
            )
        return f"Date {format_date(day)} is in the future." if day > period.today else ""

    return _with_reasons(ledger, [reason(text) for text in ledger["date"]])


def check_amounts(ledger: pd.DataFrame, chart: pd.DataFrame, period: Period) -> pd.DataFrame:
    """A zero is fine on the unused side: some systems export 0.00 instead of a blank."""

    def reason(line: pd.Series) -> str:
        filled = {side: line[side] for side in ("debit", "credit") if line[side] != ""}
        amounts = {side: parse_money(text) for side, text in filled.items()}
        for side, amount in amounts.items():
            if amount is None:
                return f'The {side} "{filled[side]}" cannot be read as an amount.'
            if amount < 0:
                other = "credit" if side == "debit" else "debit"
                return (
                    f"The {side} is negative ({format_money(amount)}). "
                    f"Enter it as a positive {other} instead."
                )
        return "The amount is zero." if amounts and not any(amounts.values()) else ""

    return _with_reasons(ledger, [reason(line) for _, line in ledger.iterrows()])


def check_cost_centre(ledger: pd.DataFrame, chart: pd.DataFrame, period: Period) -> pd.DataFrame:
    """Blank cost centres and unknown accounts are left to the rules that report those."""
    allowed: dict[str, list[str]] = {}
    for code, centres in zip(chart["account_code"], chart["cost_centres"], strict=True):
        allowed.setdefault(code, []).extend(c.strip() for c in centres.split(";") if c.strip())

    def reason(account: str, centre: str) -> str:
        centres = allowed.get(account)
        if centre == "" or not centres or centre in centres:
            return ""
        return f"Account {account} cannot use cost centre {centre}. Allowed: {', '.join(centres)}."

    pairs = zip(ledger["account_code"], ledger["cost_centre"], strict=True)
    return _with_reasons(ledger, [reason(account, centre) for account, centre in pairs])


def _with_reasons(ledger: pd.DataFrame, reasons: Iterable[str]) -> pd.DataFrame:
    """Keep the rows that have a reason."""
    reasons = pd.Series(list(reasons), ledger.index, dtype=str)
    return ledger.assign(reason=reasons)[reasons != ""]


RULES = [
    Rule(
        "Missing required fields",
        "Every ledger line needs an ID, journal, date, account, cost centre, description "
        "and an amount.",
        "error",
        check_required_fields,
    ),
    Rule(
        "Duplicate transaction ID",
        "Each transaction ID should appear only once in the ledger.",
        "error",
        check_duplicate_txn_id,
    ),
    Rule(
        "Account not in chart of accounts",
        "Every account code used in the ledger should exist in the chart of accounts.",
        "error",
        check_unknown_account,
    ),
    Rule(
        "Journal does not balance",
        "Debits should equal credits within each journal.",
        "error",
        check_unbalanced_journal,
    ),
    Rule(
        "Date outside reporting period",
        "Every date should be readable, inside the reporting period and not in the future.",
        "error",
        check_date_in_period,
    ),
    Rule(
        "Negative or zero amount",
        "Debits and credits should be readable numbers above zero.",
        "error",
        check_amounts,
    ),
    Rule(
        "Cost centre not valid for account",
        "Each account should only use the cost centres listed for it in the chart of accounts.",
        "warning",
        check_cost_centre,
    ),
]


def run_rules(ledger: pd.DataFrame, chart: pd.DataFrame, period: Period) -> pd.DataFrame:
    """Run every rule and return all exceptions in one table."""
    found = [
        rule.check(ledger, chart, period).assign(rule=rule.name, severity=rule.severity)
        for rule in RULES
    ]
    return pd.concat(found, ignore_index=True)[EXCEPTION_COLUMNS]


def count_by_rule(exceptions: pd.DataFrame) -> dict[str, int]:
    """Exceptions per rule, including rules that found nothing."""
    return {rule.name: int((exceptions["rule"] == rule.name).sum()) for rule in RULES}
