"""Web app: pick sample data or upload CSVs, see what is wrong and reconcile to the bank."""

from pathlib import Path

import pandas as pd
import streamlit as st

from dq_recon.formatting import format_date, format_money
from dq_recon.loaders import (
    BANK_FILE,
    CHART_FILE,
    LEDGER_FILE,
    LoadError,
    load_bank,
    load_chart,
    load_ledger,
)
from dq_recon.period import Period, main_financial_year, today_in_queensland
from dq_recon.recon import (
    MATCHED,
    REFERENCE_WINDOW_DAYS,
    STATUSES,
    WINDOW_DAYS,
    find_cash_account,
    reconcile,
)
from dq_recon.rules import RULES, count_by_rule, run_rules

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "data" / "sample"
SAMPLE = "Sample data"
UPLOAD = "Upload my own CSVs"

METRICS_PER_ROW = 4


def show_counts(counts: dict[str, int], help_text: dict[str, str]) -> None:
    names = list(counts)
    for start in range(0, len(names), METRICS_PER_ROW):
        group = names[start : start + METRICS_PER_ROW]
        for column, name in zip(st.columns(METRICS_PER_ROW), group, strict=False):
            column.metric(name, counts[name], help=help_text[name], border=True)


st.set_page_config(page_title="Ledger check and bank reconciliation", layout="wide")
st.title("Ledger check and bank reconciliation")
st.write(
    "Checks a general ledger against simple rules, then compares its cash entries with the "
    "bank statement. Lists everything that needs fixing."
)

choice = st.radio("Data to check", [SAMPLE, UPLOAD], horizontal=True)
if choice == SAMPLE:
    st.caption("Made-up data for a fictional Queensland public sector entity.")
    ledger_source, chart_source, bank_source = (
        SAMPLE_DIR / name for name in (LEDGER_FILE, CHART_FILE, BANK_FILE)
    )
else:
    st.caption("This is a public demo. Please don't upload real personal or company data.")
    ledger_source = st.file_uploader("General ledger (CSV)", type="csv")
    chart_source = st.file_uploader(
        "Chart of accounts (CSV)",
        type="csv",
        help="The cost_centres column lists the cost centres each account can use, "
        'separated by ";". Leave it blank to allow any.',
    )
    bank_source = st.file_uploader("Bank statement (CSV)", type="csv")
    if ledger_source is None or chart_source is None or bank_source is None:
        st.info("Upload all three files to run the checks.")
        st.stop()

try:
    ledger, chart = load_ledger(ledger_source), load_chart(chart_source)
    bank = load_bank(bank_source)
except LoadError as exc:
    st.error(str(exc))
    st.stop()

today = today_in_queensland()
default_period = main_financial_year(ledger["date"], today)
accounts = dict(zip(chart["account_code"], chart["account_name"], strict=True))
codes = list(accounts)
cash_account = find_cash_account(chart)

start_column, end_column, account_column = st.columns(3)
start = start_column.date_input("Period start", default_period.start, format="DD/MM/YYYY")
end = end_column.date_input("Period end", default_period.end, format="DD/MM/YYYY")
cash_account = account_column.selectbox(
    "Cash account to reconcile",
    codes,
    index=codes.index(cash_account) if cash_account else None,
    format_func=lambda code: f"{code} {accounts[code]}",
)
if start > end:
    st.error("The reporting period starts after it ends.")
    st.stop()

# Data quality

exceptions = run_rules(ledger, chart, Period(start, end, today))
counts = count_by_rule(exceptions)

st.header("Data quality")
st.subheader(f"{len(exceptions)} exceptions in {len(ledger):,} ledger rows")
show_counts(counts, {rule.name: rule.description for rule in RULES})
if exceptions.empty:
    st.success("No problems found.")
else:
    shown_rules = st.multiselect("Show rules", list(counts), default=list(counts))
    table = exceptions[exceptions["rule"].isin(shown_rules)].copy()
    table["severity"] = table["severity"].str.capitalize()
    table["date"] = table["date"].map(format_date)
    for side in ("debit", "credit"):
        table[side] = table[side].map(format_money)

    st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        column_order=[
            "row",
            "reason",
            "rule",
            "severity",
            "txn_id",
            "journal_id",
            "date",
            "account_code",
            "cost_centre",
            "debit",
            "credit",
            "description",
            "reference",
        ],
        column_config={
            "row": st.column_config.NumberColumn(
                "File row", help="Row number when opened in Excel"
            ),
            "reason": st.column_config.TextColumn("What is wrong", width="large"),
            "rule": "Rule",
            "severity": "Severity",
            "txn_id": "Transaction ID",
            "journal_id": "Journal ID",
            "date": "Date",
            "account_code": "Account",
            "cost_centre": "Cost centre",
            "debit": "Debit (AUD)",
            "credit": "Credit (AUD)",
            "description": "Description",
            "reference": "Reference",
        },
    )

# Reconciliation

st.header("Bank reconciliation")
if cash_account is None:
    st.info("Choose the cash account above to reconcile it to the bank.")
    st.stop()

recon = reconcile(ledger, bank, cash_account)
recon_counts = recon.counts()
by_reference, by_date = recon.matched_by().values()
unmatched = sum(count for status, count in recon_counts.items() if status != MATCHED)

st.subheader(f"{recon_counts[MATCHED]} matched, {unmatched} to look into")
st.caption(
    f"Lines are matched by reference first, within {REFERENCE_WINDOW_DAYS} business days "
    f"({by_reference} matched), then by the same amount "
    f"within {WINDOW_DAYS} business days ({by_date} matched). Descriptions can differ."
)
show_counts(recon_counts, STATUSES)

if unmatched:
    items = recon.exceptions.drop(columns="difference")
    for name in ("ledger_date", "bank_date"):
        items[name] = items[name].map(format_date)
    for name in ("ledger_amount", "bank_amount"):
        items[name] = items[name].map(format_money)
    # One side is empty for a missing item. Show a blank, not "None".
    items = items.map(lambda value: "" if value is None else str(value))
    st.dataframe(
        items,
        hide_index=True,
        width="stretch",
        column_order=[
            "status",
            "reason",
            "ledger_row",
            "txn_id",
            "ledger_date",
            "ledger_reference",
            "ledger_description",
            "ledger_amount",
            "bank_row",
            "bank_txn_id",
            "bank_date",
            "bank_reference",
            "bank_description",
            "bank_amount",
        ],
        column_config={
            "status": "Result",
            "reason": st.column_config.TextColumn("What is wrong", width="large"),
            "ledger_row": "Ledger file row",
            "txn_id": "Transaction ID",
            "ledger_date": "Ledger date",
            "ledger_reference": "Ledger reference",
            "ledger_description": "Ledger description",
            "ledger_amount": "Ledger (AUD)",
            "bank_row": "Bank file row",
            "bank_txn_id": "Bank ID",
            "bank_date": "Bank date",
            "bank_reference": "Bank reference",
            "bank_description": "Bank description",
            "bank_amount": "Bank (AUD)",
        },
    )
else:
    st.success("Every cash entry matches the bank.")

st.subheader("Totals check")
verdict = recon.totals.verdict.replace("$", r"\$")  # a bare $ starts a formula in Streamlit
if recon.totals.reconciles:
    st.success(verdict)
else:
    st.error(verdict)
st.caption("The ledger file has no opening balance, so both sides start from the bank's.")
steps = [(label, format_money(amount)) for label, amount in recon.totals.steps()]
# st.table wraps long text, so the amounts stay visible on a phone.
st.table(pd.DataFrame(steps, columns=["Step", "Amount (AUD)"]).set_index("Step"))
