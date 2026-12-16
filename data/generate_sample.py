"""Make synthetic finance files for a fictional Queensland public sector entity.

The data starts clean: every journal balances and every ledger cash line has one matching
bank line. Known errors are then added and recorded, so the tests can prove that each rule
finds exactly those, and that the reconciliation finds every difference. The same seed
always gives the same files.

Usage: uv run python data/generate_sample.py
"""

import csv
import random
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from dq_recon.formatting import parse_date
from dq_recon.loaders import (
    BANK_COLUMNS,
    BANK_FILE,
    CHART_COLUMNS,
    CHART_FILE,
    LEDGER_COLUMNS,
    LEDGER_FILE,
)
from dq_recon.recon import MATCHED, MISMATCH, NOT_IN_BANK, NOT_IN_LEDGER, WINDOW_DAYS
from dq_recon.rules import RULES

SEED = 2025
JOURNALS = 160
OPENING_BALANCE = 250_000_000  # all amounts are whole cents until they are written out
START, DAYS = date(2025, 7, 1), 175
OUTPUT = Path(__file__).parent / "sample"
REQUIRED, DUPLICATE, UNKNOWN_ACCOUNT, UNBALANCED, BAD_DATE, BAD_AMOUNT, BAD_COST_CENTRE = (
    rule.name for rule in RULES
)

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
LIMITED_COST_CENTRES = {  # every other account can use all of them
    "4000": ["CC100"],
    "4100": ["CC200", "CC300"],
    "5110": ["CC100", "CC400"],
    "5130": ["CC200", "CC300"],
}
REFERENCE_PREFIXES = {"Payment": "EFT", "Fortnightly": "PAY", "User": "INV", "State": "GRT"}
NO_BANK_REFERENCE = 40  # bank lines that arrive without one, as often happens
REWORDED = 4  # bank lines given different wording, both with and without a reference
BANK_ONLY = [  # on the bank statement but never entered in the ledger
    (date(2025, 7, 31), "MONTHLY ACCOUNT FEE", -2500),
    (date(2025, 9, 30), "INTEREST RECEIVED", 81235),
    (date(2025, 10, 31), "MERCHANT FEES", -14280),
    (date(2025, 11, 28), "DIRECT DEBIT FICTIONAL INSURANCE", -126500),
]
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
class SeededReconItem:
    status: str
    ledger_row: int | None
    txn_id: str | None
    bank_row: int | None
    bank_txn_id: str | None
    what: str


@dataclass(frozen=True)
class SampleData:
    ledger: list[dict]
    bank: list[dict]
    seeded: list[SeededError]
    seeded_recon: list[SeededReconItem]
    reworded: Sequence[SeededReconItem] = ()  # not errors: these must still match


def money(cents: int) -> str:
    return f"{cents / 100:.2f}"


def bank_wording(description: str) -> str:
    """The same payment as a bank might describe it."""
    if description.startswith("PAYMENT TO "):
        return f"DIRECT DEBIT {description.removeprefix('PAYMENT TO ')[:12].strip()} PL AU"
    return {
        "FORTNIGHTLY PAYROLL": "BULK PAYMENT SALARIES NETBANK",
        "USER FEES RECEIVED": "DEPOSIT COUNTER COLLECTIONS",
        "STATE GRANT INSTALMENT": "DIRECT CREDIT QLD GOV GRANTS",
    }[description]


def swap_digits(amount: str) -> str:
    """A common typing mistake: 4699.20 becomes 4969.20."""
    for i in range(len(amount) - 1):
        first, second = amount[i : i + 2]
        if first.isdigit() and second.isdigit() and first != second and second != "0":
            return amount[:i] + second + first + amount[i + 2 :]
    raise ValueError(f"No digits to swap in {amount}")


def allowed_cost_centres(account: str) -> list[str]:
    return LIMITED_COST_CENTRES.get(account, COST_CENTRES)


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
        reference = f"{REFERENCE_PREFIXES[description.split()[0]]}{20000 + number}"
        cost_centre = rng.choice(COST_CENTRES)
        for account, _ in lines:
            allowed = allowed_cost_centres(account)
            if cost_centre not in allowed:
                cost_centre = allowed[number % len(allowed)]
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
                    "reference": reference,
                }
            )
            if account == CASH:  # banks post a little later, and never on a weekend
                posted = next_weekday(day + timedelta(rng.randint(0, 2)))
                cash_movements.append((posted, description, cents, reference))

    cash_movements.sort(key=lambda movement: movement[0])
    bank = [
        bank_line(day, text.upper(), cents, reference)
        for day, text, cents, reference in cash_movements
    ]
    number_bank_lines(bank)
    return ledger, bank


def bank_line(day: date, description: str, cents: int, reference: str = "") -> dict:
    return {
        "bank_txn_id": "",
        "date": day.strftime("%d/%m/%Y"),
        "description": description,
        "amount": money(cents),
        "balance": "",
        "reference": reference,
    }


def number_bank_lines(bank: list[dict]) -> None:
    """Fill in IDs and running balances, so the statement always adds up like a real one."""
    balance = Decimal(OPENING_BALANCE) / 100
    for number, line in enumerate(bank, start=1):
        balance += Decimal(line["amount"])
        line.update(bank_txn_id=f"B{number:05d}", balance=f"{balance:.2f}")


def add_errors(rng: random.Random, clean: list[dict]) -> tuple[list[dict], list[SeededError]]:
    """Break chosen lines, one error each. Cash lines are left alone so the bank still agrees."""
    ledger = [dict(line) for line in clean]
    targets = iter(rng.sample([line for line in ledger if line["account_code"] != CASH], 22))
    notes: list[tuple[dict, str, str]] = []
    unbalanced: dict[str, str] = {}  # journal ID -> why its debits and credits now differ

    blanks = ["txn_id", "journal_id", "date", "account_code", "cost_centre", "description"]
    for fields in [*([name] for name in blanks), ["debit", "credit"], ["cost_centre", "date"]]:
        line = next(targets)
        if "journal_id" in fields or "debit" in fields:
            unbalanced[line["journal_id"]] = f"Knock-on from the blank {' and '.join(fields)}"
        line.update(dict.fromkeys(fields, ""))
        notes.append((line, REQUIRED, f"Blank {' and '.join(fields)}"))

    for code in ["9999", "5101", "510", "4l00"]:
        line = next(targets)
        notes.append((line, UNKNOWN_ACCOUNT, f"Account {line['account_code']} changed to {code}"))
        line["account_code"] = code

    for _ in range(3):  # the same line entered twice
        original = next(targets)
        copy = dict(original)
        unbalanced[original["journal_id"]] = "Knock-on from the line entered twice"
        ledger.insert(_position(ledger, original) + rng.randint(1, 5), copy)
        notes.append((copy, DUPLICATE, "Exact copy of an earlier line"))

    for _ in range(2):  # a different line given an ID that is already used
        earlier, later = sorted(
            (next(targets), next(targets)), key=lambda line: _position(ledger, line)
        )
        notes.append((later, DUPLICATE, f"ID changed from {later['txn_id']} to one already used"))
        later["txn_id"] = earlier["txn_id"]

    # The rest use journals with no errors so far, one error per journal.
    used = {line["journal_id"] for line, _, _ in notes} | set(unbalanced)
    free = [
        line for line in ledger if line["account_code"] != CASH and line["journal_id"] not in used
    ]
    rng.shuffle(free)

    def take(wanted=lambda line: True) -> dict:
        line = next(line for line in free if line["journal_id"] not in used and wanted(line))
        used.add(line["journal_id"])
        return line

    def amount_side(line: dict) -> str:
        return "debit" if line["debit"] else "credit"

    for _ in range(3):
        line = take()
        side = amount_side(line)
        wrong = swap_digits(line[side])
        unbalanced[line["journal_id"]] = (
            f"{side.capitalize()} on {line['txn_id']} changed from {line[side]} to {wrong}"
        )
        line[side] = wrong

    for years, what in [(-1, "Year typed one too low"), (1, "Year typed one too high")]:
        line = take(lambda line: not line["date"].startswith("29/02"))
        day = parse_date(line["date"])
        line["date"] = day.replace(year=day.year + years).strftime("%d/%m/%Y")
        notes.append((line, BAD_DATE, f"{what}: {day:%d/%m/%Y} changed to {line['date']}"))
    for wrong, what in [("30/06/2025", "the day before the period"), ("15/09/2052", "the future")]:
        line = take()
        notes.append((line, BAD_DATE, f"Date {line['date']} changed to {wrong}, {what}"))
        line["date"] = wrong

    for side, other in [("debit", "credit"), ("credit", "debit")]:  # still balances
        line = take(lambda line, side=side: line[side])
        line[side], line[other] = "", f"-{line[side]}"
        what = f"{side.capitalize()} entered as a {other} of {line[other]}"
        notes.append((line, BAD_AMOUNT, what))
    for _ in range(2):
        line = take()
        side = amount_side(line)
        notes.append((line, BAD_AMOUNT, f"{side.capitalize()} {line[side]} changed to 0.00"))
        unbalanced[line["journal_id"]] = f"Knock-on from the zero {side}"
        line[side] = "0.00"

    for account in LIMITED_COST_CENTRES:
        line = take(lambda line, account=account: line["account_code"] == account)
        wrong = next(c for c in COST_CENTRES if c not in allowed_cost_centres(account))
        what = f"Cost centre {line['cost_centre']} changed to {wrong} on account {account}"
        notes.append((line, BAD_COST_CENTRE, what))
        line["cost_centre"] = wrong
    line = take()
    what = f"Cost centre {line['cost_centre']} changed to CC999, which does not exist"
    notes.append((line, BAD_COST_CENTRE, what))
    line["cost_centre"] = "CC999"

    for journal_id, what in unbalanced.items():  # reported on the journal's first line
        first = next(line for line in ledger if line["journal_id"] == journal_id)
        notes.append((first, UNBALANCED, f"{journal_id}: {what}"))

    seeded = [
        SeededError(rule, _position(ledger, line) + 2, line["txn_id"], what)
        for line, rule, what in notes
    ]
    return ledger, sorted(seeded, key=lambda error: (error.rule, error.row))


def add_bank_errors(
    rng: random.Random, clean: list[dict], ledger: list[dict]
) -> tuple[list[dict], list[SeededReconItem], list[SeededReconItem]]:
    """Make the bank disagree with the ledger. The statement itself still adds up.

    Returns the bank lines, the errors, and the reworded lines that should still match.
    """
    bank = [dict(line) for line in clean]
    cash = {
        f"{Decimal(line['debit'] or 0) - Decimal(line['credit'] or 0):.2f}": line
        for line in ledger
        if line["account_code"] == CASH
    }
    amounts = [line["amount"] for line in bank]
    picked: list[dict] = []
    for line in rng.sample(bank, len(bank)):
        # Use amounts that appear once, and keep similar payments well apart, so there is
        # only one right answer for each error.
        clashes = any(
            line["description"] == other["description"]
            and abs(parse_date(line["date"]) - parse_date(other["date"])).days <= 3 * WINDOW_DAYS
            for other in picked
        )
        if amounts.count(line["amount"]) == 1 and not clashes:
            picked.append(line)
        if len(picked) == 6:
            break

    notes: list[tuple[str, dict | None, dict | None, str]] = []
    for line in picked[:3]:
        bank = [other for other in bank if other is not line]
        what = f"Bank line for {line['amount']} removed"
        notes.append((NOT_IN_BANK, cash[line["amount"]], None, what))
    for line in picked[3:]:
        right, wrong = line["amount"], swap_digits(line["amount"])
        notes.append((MISMATCH, cash[right], line, f"Bank amount changed from {right} to {wrong}"))
        line["amount"] = wrong
    for day, description, cents in BANK_ONLY:
        line = bank_line(day, description, cents)
        bank.append(line)
        what = f"Bank line added: {description}, {money(cents)}"
        notes.append((NOT_IN_LEDGER, None, line, what))

    # Not errors: some lines lose their reference, and some are worded differently.
    others = [line for line in bank if line["reference"] and line not in picked]
    others = [line for line in others if amounts.count(line["amount"]) == 1]
    rng.shuffle(others)
    no_reference, with_reference = others[:NO_BANK_REFERENCE], others[NO_BANK_REFERENCE:]
    for line in no_reference:
        line["reference"] = ""
    for line in with_reference[:REWORDED] + no_reference[:REWORDED]:
        before, line["description"] = line["description"], bank_wording(line["description"])
        how = "has the reference" if line["reference"] else "no reference, same amount"
        what = f"{before} reworded to {line['description']} ({how})"
        notes.append((MATCHED, cash[line["amount"]], line, what))

    bank.sort(key=lambda line: parse_date(line["date"]))
    number_bank_lines(bank)
    seeded = [
        SeededReconItem(
            status,
            _position(ledger, entry) + 2 if entry else None,
            entry["txn_id"] if entry else None,
            _position(bank, line) + 2 if line else None,
            line["bank_txn_id"] if line else None,
            what,
        )
        for status, entry, line, what in notes
    ]
    key = {NOT_IN_BANK: 0, NOT_IN_LEDGER: 1, MISMATCH: 2, MATCHED: 3}
    seeded.sort(key=lambda i: (key[i.status], i.ledger_row or i.bank_row))
    errors = [item for item in seeded if item.status != MATCHED]
    return bank, errors, [item for item in seeded if item.status == MATCHED]


def _position(ledger: list[dict], target: dict) -> int:
    """Find a line by identity: exact copies are equal, so list.index would be wrong."""
    return next(i for i, line in enumerate(ledger) if line is target)


def generate(seed: int = SEED) -> SampleData:
    rng = random.Random(seed)
    clean, clean_bank = build_clean(rng)
    ledger, seeded = add_errors(rng, clean)
    bank, seeded_recon, reworded = add_bank_errors(rng, clean_bank, ledger)
    return SampleData(ledger, bank, seeded, seeded_recon, reworded)


def seeded_errors_markdown(
    seeded: list[SeededError],
    seeded_recon: list[SeededReconItem],
    reworded: Sequence[SeededReconItem],
) -> str:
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
        "A journal that does not balance is listed once, on its first line. Some are knock-on",
        "effects of another error in this table, such as a line entered twice.",
        "",
        "## Reconciliation",
        "",
        f"`{BANK_FILE}` differs from the ledger's cash entries in exactly these",
        f"{len(seeded_recon)} ways. Every other cash entry has one bank line for the same amount,",
        "posted up to 2 days later, or on the Monday if that falls on a weekend. The running",
        "balance is correct throughout, so the totals reconcile once these are allowed for.",
        "",
        "| Result | Ledger row | Transaction ID | Bank row | Bank ID | What was done |",
        "|---|---|---|---|---|---|",
        *(
            f"| {i.status} | {i.ledger_row or '-'} | {i.txn_id or '-'} | {i.bank_row or '-'} "
            f"| {i.bank_txn_id or '-'} | {i.what} |"
            for i in seeded_recon
        ),
        "",
        "## Different wording, still a match",
        "",
        f"These {len(reworded)} bank lines are not errors. The bank words the payment differently,",
        "but it should still match, by reference or by amount and date.",
        f"{NO_BANK_REFERENCE} bank lines for ledger payments have no reference, as often happens.",
        "",
        "| Ledger row | Transaction ID | Bank row | Bank ID | What was done |",
        "|---|---|---|---|---|",
        *(
            f"| {i.ledger_row} | {i.txn_id} | {i.bank_row} | {i.bank_txn_id} | {i.what} |"
            for i in reworded
        ),
        "",
    ]
    return "\n".join(lines)


def write(sample: SampleData, folder: Path = OUTPUT) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    chart = [
        dict(
            zip(CHART_COLUMNS, [*account, ";".join(allowed_cost_centres(account[0]))], strict=True)
        )
        for account in CHART
    ]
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
        seeded_errors_markdown(sample.seeded, sample.seeded_recon, sample.reworded),
        encoding="utf-8",
    )


if __name__ == "__main__":
    sample = generate()
    write(sample)
    print(f"Wrote {len(sample.ledger)} ledger rows and {len(sample.bank)} bank rows to {OUTPUT}")
