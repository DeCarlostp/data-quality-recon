"""Web app: pick sample data or upload CSVs, see what is wrong and reconcile to the bank."""

from functools import partial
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
    MISMATCH,
    NOT_IN_BANK,
    NOT_IN_LEDGER,
    REFERENCE_WINDOW_DAYS,
    STATUSES,
    WINDOW_DAYS,
    Reconciliation,
    find_cash_account,
    reconcile,
)
from dq_recon.report import report_bytes
from dq_recon.rules import RULES, count_by_rule, run_rules

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "data" / "sample"
SAMPLE = "Sample data"
UPLOAD = "Upload my own CSVs"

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

# The results go above the settings, so they are the first thing seen on a phone.
summary = st.container()

with st.expander("Reporting period and cash account", expanded=cash_account is None):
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

period = Period(start, end, today)
exceptions = run_rules(ledger, chart, period)
counts = count_by_rule(exceptions)
recon = reconcile(ledger, bank, cash_account) if cash_account else None

# Summary

with summary:
    cards = st.container(horizontal=True)  # side by side where they fit, so fewer rows on a phone
    cards.metric(
        "Total exceptions",
        f"{len(exceptions):,}",
        help=f"Problems found in {len(ledger):,} ledger rows.",
        border=True,
    )
    if recon:
        cards.metric(MATCHED, f"{recon.counts()[MATCHED]:,}", help=STATUSES[MATCHED], border=True)
        cards.metric(
            "Unexplained difference",
            format_money(recon.totals.difference),
            help="What is left after allowing for every item listed. It should be $0.00.".replace(
                "$", r"\$"
            ),
            border=True,
        )
        st.download_button(
            "Download Excel report",
            # Built only when clicked.
            data=partial(report_bytes, exceptions, recon, period, cash_account),
            file_name=f"exceptions-report-{today:%Y-%m-%d}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            on_click="ignore",
            type="primary",
            icon=":material/download:",
        )
    else:
        st.info("Choose the cash account below to reconcile it to the bank and get the report.")


def show_exceptions() -> None:
    if exceptions.empty:
        st.success("No problems found.")
        return

    rule_column, severity_column = st.columns(2)
    rules = rule_column.multiselect(
        "Rule",
        [rule.name for rule in RULES],
        format_func=lambda name: f"{name} ({counts[name]})",
        placeholder="All rules",
    )
    severities = severity_column.multiselect(
        "Severity",
        ["error", "warning"],
        format_func=lambda severity: (
            f"{severity.capitalize()} ({(exceptions['severity'] == severity).sum()})"
        ),
        placeholder="All severities",
    )
    for rule in RULES:
        if rule.name in rules:
            st.caption(f"**{rule.name}:** {rule.description}")

    table = exceptions
    if rules:
        table = table[table["rule"].isin(rules)]
    if severities:
        table = table[table["severity"].isin(severities)]
    st.write(f"Showing {len(table):,} of {len(exceptions):,} exceptions")
    if table.empty:
        st.info("No exceptions match these filters.")
        return

    table = table.assign(
        severity=table["severity"].str.capitalize(),
        date=table["date"].map(format_date),
        debit=table["debit"].map(format_money),
        credit=table["credit"].map(format_money),
    )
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


def show_reconciliation(recon: Reconciliation) -> None:
    recon_counts = recon.counts()
    by_reference, by_date = recon.matched_by().values()
    unmatched = sum(count for status, count in recon_counts.items() if status != MATCHED)

    st.subheader(f"{recon_counts[MATCHED]:,} matched, {unmatched:,} to look into")
    st.caption(
        f"Lines are matched by reference first, within {REFERENCE_WINDOW_DAYS} business days "
        f"({by_reference} matched), then by the same amount "
        f"within {WINDOW_DAYS} business days ({by_date} matched). Descriptions can differ."
    )
    cards = st.container(horizontal=True)
    for status in (MISMATCH, NOT_IN_BANK, NOT_IN_LEDGER):
        cards.metric(status, f"{recon_counts[status]:,}", help=STATUSES[status], border=True)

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


exceptions_tab, recon_tab = st.tabs(["Exceptions", "Reconciliation"])
with exceptions_tab:
    show_exceptions()
with recon_tab:
    if recon:
        show_reconciliation(recon)
    else:
        st.info("Choose the cash account above to reconcile it to the bank.")
