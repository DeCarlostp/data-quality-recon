from decimal import Decimal

import generate_sample
import pandas as pd
import pytest

from dq_recon.loaders import BANK_COLUMNS, LEDGER_COLUMNS
from dq_recon.recon import (
    MATCHED,
    MISMATCH,
    NOT_IN_BANK,
    NOT_IN_LEDGER,
    STATUSES,
    find_cash_account,
    reconcile,
)

SEEDED = generate_sample.generate().seeded_recon


def make_ledger(*entries):
    """Entries are (date, signed amount, description)."""
    rows = []
    for number, (day, amount, description) in enumerate(entries, start=2):
        side = "credit" if amount.startswith("-") else "debit"
        line = dict.fromkeys(LEDGER_COLUMNS, "") | {
            "row": number,
            "date": day,
            "account_code": "1000",
            "description": description,
            side: amount.lstrip("-"),
        }
        rows.append(line)
    return pd.DataFrame(rows, columns=["row", *LEDGER_COLUMNS])


def make_bank(*entries, opening="100.00"):
    balance, rows = Decimal(opening), []
    for number, (day, amount, description) in enumerate(entries, start=2):
        balance += Decimal(amount)
        rows.append([number, f"B{number}", day, description, amount, str(balance)])
    return pd.DataFrame(rows, columns=["row", *BANK_COLUMNS])


def pairs(recon, status):
    items = recon.items[recon.items["status"] == status]
    return sorted(zip(items["ledger_row"], items["bank_row"], strict=True))


@pytest.mark.parametrize("status", [NOT_IN_BANK, NOT_IN_LEDGER, MISMATCH])
def test_finds_exactly_the_seeded_items(status, ledger, bank):
    expected = {
        (i.ledger_row, i.txn_id, i.bank_row, i.bank_txn_id) for i in SEEDED if i.status == status
    }
    assert expected, "nothing seeded for this status"
    found = reconcile(ledger, bank, "1000").items
    found = found[found["status"] == status]
    columns = ["ledger_row", "txn_id", "bank_row", "bank_txn_id"]
    assert len(found) == len(expected)
    assert set(found[columns].itertuples(index=False, name=None)) == expected


def test_every_line_is_reported_once(ledger, bank):
    items = reconcile(ledger, bank, "1000").items
    cash_rows = ledger.loc[ledger["account_code"] == "1000", "row"]
    assert sorted(items["ledger_row"].dropna()) == sorted(cash_rows)
    assert sorted(items["bank_row"].dropna()) == sorted(bank["row"])


def test_sample_totals_reconcile(ledger, bank):
    totals = reconcile(ledger, bank, "1000").totals
    assert totals.opening == Decimal("2500000.00")
    assert totals.opening + totals.bank_movements == totals.bank_closing
    assert totals.bank_closing == Decimal(bank["balance"].iloc[-1])
    assert totals.ledger_closing != totals.bank_closing
    assert totals.adjusted_closing == totals.bank_closing
    assert totals.reconciles


def test_a_bank_line_lost_from_the_file_breaks_the_totals(ledger, bank):
    lost = Decimal(bank["amount"].iloc[10])
    totals = reconcile(ledger, bank.drop(index=10), "1000").totals
    assert not totals.reconciles
    assert totals.difference == lost
    assert "do not reconcile" in totals.verdict


@pytest.mark.parametrize(
    ("bank_date", "matches"),
    [
        ("06/07/2025", False),
        ("07/07/2025", True),
        ("10/07/2025", True),
        ("13/07/2025", True),
        ("14/07/2025", False),
    ],
)
def test_window_is_three_days_either_way(bank_date, matches):
    ledger = make_ledger(("10/07/2025", "-5.00", "Pens"))
    recon = reconcile(ledger, make_bank((bank_date, "-5.00", "CARD 123")), "1000")
    assert recon.counts()[MATCHED] == int(matches)
    assert recon.totals.reconciles


def test_repeated_amounts_match_one_to_one():
    ledger = make_ledger(
        ("01/07/2025", "-5.00", "A"), ("03/07/2025", "-5.00", "B"), ("05/07/2025", "-5.00", "C")
    )
    # The only way to match two pairs is row 3 with row 2, and row 4 with row 3.
    bank = make_bank(("05/07/2025", "-5.00", "X"), ("08/07/2025", "-5.00", "Y"))
    recon = reconcile(ledger, bank, "1000")
    assert pairs(recon, MATCHED) == [(3, 2), (4, 3)]
    assert recon.counts()[NOT_IN_BANK] == 1


def test_mismatch_needs_the_same_description_and_direction():
    ledger = make_ledger(("01/07/2025", "-50.00", "Rent"), ("01/07/2025", "-70.00", "Power"))
    bank = make_bank(("01/07/2025", "50.10", "RENT"), ("02/07/2025", "-77.00", "power"))
    recon = reconcile(ledger, bank, "1000")
    assert pairs(recon, MISMATCH) == [(3, 3)]
    assert recon.counts() == {MATCHED: 0, MISMATCH: 1, NOT_IN_BANK: 1, NOT_IN_LEDGER: 1}
    assert recon.totals.reconciles


def test_newest_first_statement_gives_the_same_totals(ledger, bank):
    expected = reconcile(ledger, bank, "1000").totals
    assert reconcile(ledger, bank.iloc[::-1], "1000").totals == expected


def test_unreadable_ledger_lines_are_listed_not_dropped():
    ledger = make_ledger(("", "-5.00", "No date"), ("01/07/2025", "abc", "Bad amount"))
    recon = reconcile(ledger, make_bank(("01/07/2025", "-5.00", "X")), "1000")
    assert recon.counts()[NOT_IN_BANK] == 2
    assert recon.items["reason"].str.contains("no readable").sum() == 2
    assert recon.totals.reconciles


def test_no_cash_entries_means_every_bank_line_is_missing(ledger, bank):
    recon = reconcile(ledger.head(0), bank, "1000")
    assert recon.counts() == dict.fromkeys(STATUSES, 0) | {NOT_IN_LEDGER: len(bank)}
    assert recon.totals.reconciles


def test_cash_account_is_found_from_its_name(chart):
    assert find_cash_account(chart) == "1000"
    assert find_cash_account(chart[chart["account_code"] != "1000"]) is None
