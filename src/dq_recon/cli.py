"""Command line entry point: dq-recon <folder>."""

import argparse
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

from dq_recon.formatting import format_date, format_money, parse_date
from dq_recon.loaders import (
    BANK_FILE,
    CHART_FILE,
    LEDGER_FILE,
    LoadError,
    load_bank,
    load_chart,
    load_ledger,
)
from dq_recon.period import main_financial_year, today_in_queensland
from dq_recon.recon import Reconciliation, find_cash_account, reconcile
from dq_recon.report import report_bytes
from dq_recon.rules import RULES, count_by_rule, run_rules


def _date(text: str) -> date:
    day = parse_date(text)
    if day is None:
        raise argparse.ArgumentTypeError(f'"{text}" is not a date like 01/07/2025')
    return day


def _xlsx(text: str) -> Path:
    path = Path(text)
    if path.suffix.lower() != ".xlsx":
        raise argparse.ArgumentTypeError(f'"{text}" should end in .xlsx')
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="dq-recon",
        description="Check finance files for data quality problems and reconcile them to the bank.",
    )
    parser.add_argument(
        "folder", type=Path, help=f"folder with {LEDGER_FILE}, {CHART_FILE} and {BANK_FILE}"
    )
    default = "default: the financial year most ledger dates fall in"
    parser.add_argument("--from", dest="start", type=_date, help=f"period start ({default})")
    parser.add_argument("--to", dest="end", type=_date, help=f"period end ({default})")
    parser.add_argument(
        "--cash-account", help="ledger account to reconcile (default: found from its name)"
    )
    parser.add_argument("--out", type=_xlsx, help="write an Excel report, such as report.xlsx")
    args = parser.parse_args(argv)

    try:
        ledger = load_ledger(args.folder / LEDGER_FILE)
        chart = load_chart(args.folder / CHART_FILE)
        bank = load_bank(args.folder / BANK_FILE)
    except LoadError as exc:
        return _fail(str(exc))

    period = main_financial_year(ledger["date"], today_in_queensland())
    period = replace(period, start=args.start or period.start, end=args.end or period.end)
    if period.start > period.end:
        return _fail("The reporting period starts after it ends.")

    cash_account = args.cash_account or find_cash_account(chart)
    if cash_account is None:
        return _fail("No cash account found in the chart of accounts. Use --cash-account.")
    if cash_account not in set(chart["account_code"]):
        return _fail(f"Cash account {cash_account} is not in the chart of accounts.")

    exceptions = run_rules(ledger, chart, period)
    counts = count_by_rule(exceptions)
    width = max(len(rule.name) for rule in RULES)

    print(f"Checked {len(ledger)} ledger rows")
    print(f"Reporting period: {format_date(period.start)} to {format_date(period.end)}\n")
    print(f"{'Rule':<{width}}  Severity  Exceptions")
    for rule in RULES:
        print(f"{rule.name:<{width}}  {rule.severity:<8}  {counts[rule.name]:>10}")
    print(f"\nTotal exceptions: {len(exceptions)}")

    recon = reconcile(ledger, bank, cash_account)
    _print_reconciliation(recon, cash_account, len(bank))

    if args.out:
        try:
            args.out.write_bytes(report_bytes(exceptions, recon, period, cash_account))
        except OSError as exc:
            return _fail(f"Could not write {args.out}: {exc.strerror}. Is it open in Excel?")
        print(f"\nExcel report written to {args.out}")
    return 0


def _print_reconciliation(recon: Reconciliation, cash_account: str, bank_lines: int) -> None:
    print(f"\nBank reconciliation: ledger account {cash_account} to {bank_lines} bank lines\n")
    for status, count in recon.counts().items():
        print(f"{status:<20}{count:>5}")
    by_reference, by_date = recon.matched_by().values()
    print(f"\nOf the matched: {by_reference} by reference, {by_date} by amount and date")

    steps = [(label, format_money(amount)) for label, amount in recon.totals.steps()]
    width = max(len(label) for label, _ in steps)
    print("\nTotals check (AUD)")
    for label, amount in steps:
        print(f"{label:<{width}}  {amount:>16}")
    print(f"\n{recon.totals.verdict}")


def _fail(message: str) -> int:
    print(f"Error: {message}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
