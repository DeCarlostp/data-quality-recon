"""Make synthetic finance files for a fictional Queensland public sector entity.

The data starts clean: every journal balances and every ledger cash line has one matching
bank line. Known errors are then added and recorded, so the tests can prove that each rule
finds exactly those. The same seed always gives the same files.

Usage: uv run python data/generate_sample.py
"""

import csv
import random
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from dq_recon.loaders import CHART_COLUMNS, CHART_FILE, LEDGER_COLUMNS, LEDGER_FILE
from dq_recon.rules import RULES

SEED = 2025
JOURNALS = 160
OPENING_BALANCE = 250_000_000  # all amounts are whole cents until they are written out
START, DAYS = date(2025, 7, 1), 175
OUTPUT = Path(__file__).parent / "sample"
BANK_FILE = "bank_statement.csv"
BANK_COLUMNS = ["bank_txn_id", "date", "description", "amount", "balance"]
REQUIRED, DUPLICATE, UNKNOWN_ACCOUNT = (rule.name for rule in RULES)

CASH, GST_PAID, GST_COLLECTED, PAYG, SALARIES, SUPER = "1000 1200 2100 2200 5000 5010".split()
CHART = [
    (CASH, "Cash at bank", "Asset"),
    ("1100", "Trade receivables", "Asset"),
    (GST_PAID, "GST paid", "Asset"),
    ("1500", "Plant and equipment", "Asset"),
    ("2000", "Trade payables", "Liability"),
    (GST_COLLECTED, "GST collected", "Liability"),
    (PAYG, "PAYG withholding payable", "Liability"),
    ("3000", "Accumulated surplus", "Equity"),
    ("4000", "State grant funding", "Revenue"),
    ("4100", "User charges and fees", "Revenue"),
    (SALARIES, "Salaries and wages", "Expense"),
    (SUPER, "Employer superannuation", "Expense"),
    ("5100", "Office supplies", "Expense"),
    ("5110", "IT software and services", "Expense"),
    ("5120", "Utilities", "Expense"),
    ("5130", "Repairs and maintenance", "Expense"),
    ("5140", "Travel", "Expense"),
    ("5150", "Training and development", "Expense"),
]
COST_CENTRES = ["CC100", "CC200", "CC300", "CC400"]
SUPPLIERS = [  # fictional
    ("Example Stationery Co", "5100"),
    ("Sample Cloud Services", "5110"),
    ("Demo Energy", "5120"),
    ("Placeholder Maintenance", "5130"),
    ("Mock Travel Agency", "5140"),
    ("Test Training Group", "5150"),
]


@dataclass(frozen=True)
class SeededError:
    rule: str
    row: int
    txn_id: str
    what: str


@dataclass(frozen=True)
class SampleData:
    ledger: list[dict]
    bank: list[dict]
    seeded: list[SeededError]


def money(cents: int) -> str:
    return f"{cents / 100:.2f}"


def journal_lines(rng: random.Random) -> tuple[str, list[tuple[str, int]]]:
    """One balanced journal: (description, [(account, cents)]). Debits are positive."""
    kind = rng.choices(["supplier", "payroll", "fees", "grant"], weights=[60, 15, 20, 5])[0]
    if kind == "supplier":
        supplier, account = rng.choice(SUPPLIERS)
        net = rng.randint(50, 8_000) * 100
        gst = net // 10
        lines = [(account, net), (GST_PAID, gst), (CASH, -(net + gst))]
        return f"Payment to {supplier}", lines
    if kind == "payroll":
        gross = rng.randint(40_000, 90_000) * 100
        superannuation, tax = gross * 12 // 100, gross * 22 // 100
        lines = [(SALARIES, gross), (SUPER, superannuation), (PAYG, -tax)]
        return "Fortnightly payroll", [*lines, (CASH, -(gross + superannuation - tax))]
    if kind == "fees":
        net = rng.randint(100, 5_000) * 100
        gst = net // 10
        return "User fees received", [(CASH, net + gst), ("4100", -net), (GST_COLLECTED, -gst)]
    amount = rng.randint(200, 600) * 100_000
    return "State grant instalment", [(CASH, amount), ("4000", -amount)]


def next_weekday(day: date) -> date:
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def build_clean(rng: random.Random) -> tuple[list[dict], list[dict]]:
    ledger, cash_movements = [], []
    days = sorted(next_weekday(START + timedelta(rng.randrange(DAYS))) for _ in range(JOURNALS))
    for number, day in enumerate(days, start=1):
        description, lines = journal_lines(rng)
        cost_centre = rng.choice(COST_CENTRES)
        for account, cents in lines:
            ledger.append(
                {
                    "txn_id": f"T{len(ledger) + 1:05d}",
                    "journal_id": f"J{number:04d}",
                    "date": day.strftime("%d/%m/%Y"),
                    "account_code": account,
                    "cost_centre": cost_centre,
                    "debit": money(cents) if cents > 0 else "",
                    "credit": money(-cents) if cents < 0 else "",
                    "description": description,
                }
            )
            if account == CASH:  # banks post the same day or up to two days later
                posted = next_weekday(day + timedelta(rng.randint(0, 2)))
                cash_movements.append((posted, description, cents))

    bank, balance = [], OPENING_BALANCE
    for posted, description, cents in sorted(cash_movements, key=lambda movement: movement[0]):
        balance += cents
        bank.append(
            {
                "bank_txn_id": f"B{len(bank) + 1:05d}",
                "date": posted.strftime("%d/%m/%Y"),
                "description": description.upper(),
                "amount": money(cents),
                "balance": money(balance),
            }
        )
    return ledger, bank


def add_errors(rng: random.Random, clean: list[dict]) -> tuple[list[dict], list[SeededError]]:
    """Break chosen lines, one error each. Cash lines are left alone so the bank still agrees."""
    ledger = [dict(line) for line in clean]
    targets = iter(rng.sample([line for line in ledger if line["account_code"] != CASH], 22))
    notes: list[tuple[dict, str, str]] = []

    blanks = ["txn_id", "journal_id", "date", "account_code", "cost_centre", "description"]
    for fields in [*([name] for name in blanks), ["debit", "credit"], ["cost_centre", "date"]]:
        line = next(targets)
        line.update(dict.fromkeys(fields, ""))
        notes.append((line, REQUIRED, f"Blank {' and '.join(fields)}"))

    for code in ["9999", "5101", "510", "4l00"]:
        line = next(targets)
        notes.append((line, UNKNOWN_ACCOUNT, f"Account {line['account_code']} changed to {code}"))
        line["account_code"] = code

    for _ in range(3):  # the same line entered twice
        original = next(targets)
        copy = dict(original)
        ledger.insert(_position(ledger, original) + rng.randint(1, 5), copy)
        notes.append((copy, DUPLICATE, "Exact copy of an earlier line"))

    for _ in range(2):  # a different line given an ID that is already used
        earlier, later = sorted(
            (next(targets), next(targets)), key=lambda line: _position(ledger, line)
        )
        notes.append((later, DUPLICATE, f"ID changed from {later['txn_id']} to one already used"))
        later["txn_id"] = earlier["txn_id"]

    seeded = [
        SeededError(rule, _position(ledger, line) + 2, line["txn_id"], what)
        for line, rule, what in notes
    ]
    return ledger, sorted(seeded, key=lambda error: (error.rule, error.row))


def _position(ledger: list[dict], target: dict) -> int:
    """Find a line by identity: exact copies are equal, so list.index would be wrong."""
    return next(i for i, line in enumerate(ledger) if line is target)


def generate(seed: int = SEED) -> SampleData:
    rng = random.Random(seed)
    clean, bank = build_clean(rng)
    ledger, seeded = add_errors(rng, clean)
    return SampleData(ledger, bank, seeded)


def seeded_errors_markdown(seeded: list[SeededError]) -> str:
    lines = [
        "# Seeded errors",
        "",
        "Made by `data/generate_sample.py`. Do not edit by hand.",
        "",
        f"`{LEDGER_FILE}` contains exactly these {len(seeded)} errors. Row is the row number",
        "when the file is opened in Excel (the header is row 1).",
        "",
        "| Rule | Row | Transaction ID | What was done |",
        "|---|---|---|---|",
        *(f"| {e.rule} | {e.row} | {e.txn_id or '(blank)'} | {e.what} |" for e in seeded),
        "",
        "Side effect: journals with a duplicated line or a blank amount no longer balance.",
        "",
        f"`{BANK_FILE}` has no seeded errors yet. It matches the ledger's cash lines, with",
        "some posted a few days later, as happens with a real bank.",
        "",
    ]
    return "\n".join(lines)


def write(sample: SampleData, folder: Path = OUTPUT) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    chart = [dict(zip(CHART_COLUMNS, account, strict=True)) for account in CHART]
    for name, columns, rows in [
        (LEDGER_FILE, LEDGER_COLUMNS, sample.ledger),
        (BANK_FILE, BANK_COLUMNS, sample.bank),
        (CHART_FILE, CHART_COLUMNS, chart),
    ]:
        with (folder / name).open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, columns, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    (folder / "SEEDED_ERRORS.md").write_text(
        seeded_errors_markdown(sample.seeded), encoding="utf-8"
    )


if __name__ == "__main__":
    sample = generate()
    write(sample)
    print(f"Wrote {len(sample.ledger)} ledger rows and {len(sample.bank)} bank rows to {OUTPUT}")
