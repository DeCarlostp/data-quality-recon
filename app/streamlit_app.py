"""Web app: pick sample data or upload CSVs, see what is wrong with them."""

from pathlib import Path

import streamlit as st

from dq_recon.formatting import format_date, format_money
from dq_recon.loaders import CHART_FILE, LEDGER_FILE, LoadError, load_chart, load_ledger
from dq_recon.rules import RULES, count_by_rule, run_rules

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "data" / "sample"
SAMPLE = "Sample data"
UPLOAD = "Upload my own CSVs"

st.set_page_config(page_title="Ledger data quality check", layout="wide")
st.title("Ledger data quality check")
st.write("Checks a general ledger against simple rules and lists the rows that need fixing.")

choice = st.radio("Data to check", [SAMPLE, UPLOAD], horizontal=True)
if choice == SAMPLE:
    st.caption("Made-up data for a fictional Queensland public sector entity.")
    ledger_source, chart_source = SAMPLE_DIR / LEDGER_FILE, SAMPLE_DIR / CHART_FILE
else:
    st.caption("This is a public demo. Please don't upload real personal or company data.")
    ledger_source = st.file_uploader("General ledger (CSV)", type="csv")
    chart_source = st.file_uploader("Chart of accounts (CSV)", type="csv")
    if ledger_source is None or chart_source is None:
        st.info("Upload both files to run the checks.")
        st.stop()

try:
    ledger, chart = load_ledger(ledger_source), load_chart(chart_source)
except LoadError as exc:
    st.error(str(exc))
    st.stop()

exceptions = run_rules(ledger, chart)
counts = count_by_rule(exceptions)

st.subheader(f"{len(exceptions)} exceptions in {len(ledger):,} ledger rows")
for column, rule in zip(st.columns(len(RULES)), RULES, strict=True):
    column.metric(rule.name, counts[rule.name], help=rule.description, border=True)

if exceptions.empty:
    st.success("No problems found.")
    st.stop()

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
    ],
    column_config={
        "row": st.column_config.NumberColumn("File row", help="Row number when opened in Excel"),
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
    },
)
