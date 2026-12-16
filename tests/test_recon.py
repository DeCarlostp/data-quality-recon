from decimal import Decimal

import generate_sample
import pandas as pd
import pytest

from dq_recon.loaders import BANK_COLUMNS, LEDGER_COLUMNS
from dq_recon.recon import (
    BY_AMOUNT_AND_DATE,
    BY_REFERENCE,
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
    """Entries are (date, signed amount, description, optional reference)."""
    rows = []
    for number, (day, amount, description, *reference) in enumerate(entries, start=2):
        side = "credit" if amount.startswith("-") else "debit"
        line = dict.fromkeys(LEDGER_COLUMNS, "") | {
            "row": number,
            "date": day,
            "account_code": "1000",
            "description": description,
            "reference": "".join(reference),
            side: amount.lstrip("-"),
        }
        rows.append(line)
    return pd.DataFrame(rows, columns=["row", *LEDGER_COLUMNS])


def make_bank(*entries, opening="100.00"):
    balance, rows = Decimal(opening), []
    for number, (day, amount, description, *reference) in enumerate(entries, start=2):
        balance += Decimal(amount)
        line = [number, f"B{number}", day, description, amount, str(balance), "".join(reference)]
        rows.append(line)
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
        ("04/07/2025", False),  # Friday, 4 business days before
        ("07/07/2025", True),  # Monday, 3 before
        ("10/07/2025", True),
        ("14/07/2025", True),  # Monday, 2 after
        ("15/07/2025", True),  # Tuesday, 3 after
        ("16/07/2025", False),  # Wednesday, 4 after
    ],
)
def test_window_is_three_business_days_either_way(bank_date, matches):
    ledger = make_ledger(("10/07/2025", "-5.00", "Pens"))  # a Thursday
    recon = reconcile(ledger, make_bank((bank_date, "-5.00", "CARD 123")), "1000")
    assert recon.counts()[MATCHED] == int(matches)
    assert recon.totals.reconciles


def test_thursday_entry_matches_monday_bank_line():
    ledger = make_ledger(("10/07/2025", "-5.00", "Pens"))
    bank = make_bank(("14/07/2025", "-5.00", "CARD 123"))
    assert pairs(reconcile(ledger, bank, "1000"), MATCHED) == [(2, 2)]


def test_sample_thursday_entries_posted_on_monday_match(ledger, bank):
    """Includes lines with no bank reference, which rely on the date window."""
    items = reconcile(ledger, bank, "1000").items
    both = items[items["ledger_row"].notna() & items["bank_row"].notna()]
    days_apart = [(b - a).days for a, b in zip(both["ledger_date"], both["bank_date"], strict=True)]
    late = both[[days == 4 for days in days_apart]]
    assert {day.weekday() for day in late["ledger_date"]} == {3}
    assert {day.weekday() for day in late["bank_date"]} == {0}
    assert BY_AMOUNT_AND_DATE in set(late["matched_by"])


@pytest.mark.parametrize("weekend_day", ["12/07/2025", "13/07/2025"])
def test_weekend_dates_count_as_the_friday_before(weekend_day):
    ledger = make_ledger((weekend_day, "-5.00", "Pens"))
    for bank_date, matches in [("16/07/2025", 1), ("17/07/2025", 0)]:
        recon = reconcile(ledger, make_bank((bank_date, "-5.00", "X")), "1000")
        assert recon.counts()[MATCHED] == matches


def test_reworded_bank_descriptions_still_match(ledger, bank):
    reworded = generate_sample.generate().reworded
    items = reconcile(ledger, bank, "1000").items.set_index("bank_row")
    methods = set()
    for seeded in reworded:
        item = items.loc[seeded.bank_row]
        assert item["status"] == MATCHED
        assert item["ledger_row"] == seeded.ledger_row
        assert item["bank_description"] != item["ledger_description"].upper()
        methods.add(item["matched_by"])
    assert methods == {BY_REFERENCE, BY_AMOUNT_AND_DATE}


def test_same_reference_matches_whatever_the_wording():
    ledger = make_ledger(("01/07/2025", "-5.00", "Pens", "EFT1"))
    recon = reconcile(ledger, make_bank(("14/07/2025", "-5.00", "CARD 123", "eft1")), "1000")
    assert pairs(recon, MATCHED) == [(2, 2)]
    assert recon.matched_by() == {BY_REFERENCE: 1, BY_AMOUNT_AND_DATE: 0}


@pytest.mark.parametrize(("bank_amount", "status"), [("-5.00", MATCHED), ("-6.00", MISMATCH)])
@pytest.mark.parametrize(
    ("bank_date", "pairs_up"),
    [
        ("30/06/2025", False),  # Monday, 11 business days before
        ("01/07/2025", True),  # Tuesday, 10 before
        ("29/07/2025", True),  # Tuesday, 10 after
        ("30/07/2025", False),  # Wednesday, 11 after
    ],
)
def test_same_reference_needs_dates_within_ten_business_days(
    bank_date, pairs_up, bank_amount, status
):
    ledger = make_ledger(("15/07/2025", "-5.00", "Rent", "CUST7"))  # a Tuesday
    recon = reconcile(ledger, make_bank((bank_date, bank_amount, "DD", "CUST7")), "1000")
    expected = {status: 1} if pairs_up else {NOT_IN_BANK: 1, NOT_IN_LEDGER: 1}
    assert recon.counts() == dict.fromkeys(STATUSES, 0) | expected
    assert recon.totals.reconciles


@pytest.mark.parametrize(
    ("august", "status"), [("-50.00", MATCHED), ("-55.00", MISMATCH)], ids=["same", "differs"]
)
def test_monthly_reference_never_pairs_the_wrong_months(august, status):
    """The bank has no July line, so August and September must not shift up a month."""
    ledger = make_ledger(
        ("01/07/2025", "-50.00", "Rent", "CUST7"),
        ("01/08/2025", "-50.00", "Rent", "CUST7"),
        ("01/09/2025", "-50.00", "Rent", "CUST7"),
    )
    bank = make_bank(
        ("04/08/2025", august, "DD CUST7", "CUST7"), ("02/09/2025", "-50.00", "DD", "CUST7")
    )
    recon = reconcile(ledger, bank, "1000")
    assert (3, 2) in pairs(recon, status)
    assert (4, 3) in pairs(recon, MATCHED)
    missing = recon.items[recon.items["status"] == NOT_IN_BANK]
    assert list(missing["ledger_row"]) == [2]
    assert recon.counts()[NOT_IN_LEDGER] == 0
    assert recon.totals.reconciles


def test_reference_is_used_before_amount_and_date():
    ledger = make_ledger(("01/07/2025", "-5.00", "A", "EFT1"), ("01/07/2025", "-5.00", "B", "EFT2"))
    bank = make_bank(("01/07/2025", "-5.00", "X", "EFT2"), ("02/07/2025", "-5.00", "Y"))
    recon = reconcile(ledger, bank, "1000")
    assert pairs(recon, MATCHED) == [(2, 3), (3, 2)]
    assert recon.matched_by() == {BY_REFERENCE: 1, BY_AMOUNT_AND_DATE: 1}


def test_different_references_fall_back_to_amount_and_date():
    ledger = make_ledger(("01/07/2025", "-5.00", "A", "EFT1"))
    recon = reconcile(ledger, make_bank(("02/07/2025", "-5.00", "X", "NAB99")), "1000")
    assert recon.matched_by() == {BY_REFERENCE: 0, BY_AMOUNT_AND_DATE: 1}


def test_reused_reference_pairs_equal_amounts_first():
    ledger = make_ledger(("01/07/2025", "-5.00", "A", "EFT1"), ("02/07/2025", "-7.00", "B", "EFT1"))
    bank = make_bank(("01/07/2025", "-7.00", "X", "EFT1"), ("02/07/2025", "-6.00", "Y", "EFT1"))
    recon = reconcile(ledger, bank, "1000")
    assert pairs(recon, MATCHED) == [(3, 2)]
    assert pairs(recon, MISMATCH) == [(2, 3)]
    assert recon.totals.reconciles


def test_repeated_amounts_match_one_to_one():
    ledger = make_ledger(
        ("01/07/2025", "-5.00", "A"), ("03/07/2025", "-5.00", "B"), ("04/07/2025", "-5.00", "C")
    )
    # The only way to match two pairs is row 3 with row 2, and row 4 with row 3.
    bank = make_bank(("07/07/2025", "-5.00", "X"), ("09/07/2025", "-5.00", "Y"))
    recon = reconcile(ledger, bank, "1000")
    assert pairs(recon, MATCHED) == [(3, 2), (4, 3)]
    assert recon.counts()[NOT_IN_BANK] == 1


def test_mismatch_needs_the_same_reference_not_the_same_description():
    ledger = make_ledger(
        ("01/07/2025", "-50.00", "Rent"), ("01/07/2025", "-70.00", "Power", "EFT2")
    )
    bank = make_bank(("01/07/2025", "-50.10", "RENT"), ("02/07/2025", "-77.00", "DD 9", "EFT2"))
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
