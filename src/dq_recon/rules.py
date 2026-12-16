"""Data quality rules.

Each check is a small pure function: tables in, problem rows out. A problem row is the
original ledger row plus a plain-English `reason`.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

import pandas as pd

from dq_recon.loaders import LEDGER_COLUMNS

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
    check: Callable[[pd.DataFrame, pd.DataFrame], pd.DataFrame]


def check_required_fields(ledger: pd.DataFrame, chart: pd.DataFrame) -> pd.DataFrame:
    def reason(line: pd.Series) -> str:
        missing = [label for field, label in REQUIRED_FIELDS.items() if line[field] == ""]
        if line["debit"] == "" and line["credit"] == "":
            missing.append("amount (no debit or credit)")
        return f"Missing {', '.join(missing)}." if missing else ""

    reasons = pd.Series([reason(line) for _, line in ledger.iterrows()], ledger.index, dtype=str)
    return ledger.assign(reason=reasons)[reasons != ""]


def check_duplicate_txn_id(ledger: pd.DataFrame, chart: pd.DataFrame) -> pd.DataFrame:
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


def check_unknown_account(ledger: pd.DataFrame, chart: pd.DataFrame) -> pd.DataFrame:
    """Blank codes are left to the required fields rule, so a row is not reported twice."""
    code = ledger["account_code"]
    unknown = ledger[(code != "") & ~code.isin(chart["account_code"])]
    return unknown.assign(
        reason=[
            f"Account code {code} is not in the chart of accounts."
            for code in unknown["account_code"]
        ]
    )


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
]


def run_rules(ledger: pd.DataFrame, chart: pd.DataFrame) -> pd.DataFrame:
    """Run every rule and return all exceptions in one table."""
    found = [
        rule.check(ledger, chart).assign(rule=rule.name, severity=rule.severity) for rule in RULES
    ]
    return pd.concat(found, ignore_index=True)[EXCEPTION_COLUMNS]


def count_by_rule(exceptions: pd.DataFrame) -> dict[str, int]:
    """Exceptions per rule, including rules that found nothing."""
    return {rule.name: int((exceptions["rule"] == rule.name).sum()) for rule in RULES}
