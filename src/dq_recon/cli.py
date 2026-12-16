"""Command line entry point: dq-recon <folder>."""

import argparse
import sys
from pathlib import Path

from dq_recon.loaders import CHART_FILE, LEDGER_FILE, LoadError, load_chart, load_ledger
from dq_recon.rules import RULES, count_by_rule, run_rules


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="dq-recon", description="Check finance files for data quality problems."
    )
    parser.add_argument("folder", type=Path, help=f"folder with {LEDGER_FILE} and {CHART_FILE}")
    args = parser.parse_args(argv)

    try:
        ledger = load_ledger(args.folder / LEDGER_FILE)
        chart = load_chart(args.folder / CHART_FILE)
    except LoadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    exceptions = run_rules(ledger, chart)
    counts = count_by_rule(exceptions)
    width = max(len(rule.name) for rule in RULES)

    print(f"Checked {len(ledger)} ledger rows\n")
    print(f"{'Rule':<{width}}  Severity  Exceptions")
    for rule in RULES:
        print(f"{rule.name:<{width}}  {rule.severity:<8}  {counts[rule.name]:>10}")
    print(f"\nTotal exceptions: {len(exceptions)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
