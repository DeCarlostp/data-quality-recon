from io import BytesIO

import pytest

from dq_recon.loaders import (
    BANK_COLUMNS,
    LEDGER_COLUMNS,
    LoadError,
    load_bank,
    load_chart,
    load_ledger,
)

HEADER = ",".join(LEDGER_COLUMNS)


def test_codes_stay_text_and_blank_lines_keep_row_numbers():
    text = (
        f"{HEADER}\nT1,J1,01/07/2025, 0410 ,CC1,5.00,,Pens\n\nT2,J1,01/07/2025,0410,CC1,,5.00,NA\n"
    )
    ledger = load_ledger(BytesIO(text.encode("utf-8-sig")))
    assert list(ledger["account_code"]) == ["0410", "0410"]
    assert list(ledger["row"]) == [2, 4]
    assert ledger["description"].iloc[1] == "NA"


def test_windows_encoding_is_accepted():
    text = f"{HEADER}\nT1,J1,01/07/2025,5100,CC1,5.00,,Café\n"
    assert load_ledger(BytesIO(text.encode("cp1252")))["description"].iloc[0] == "Café"


def test_missing_columns_are_named():
    with pytest.raises(LoadError, match="missing these columns: journal_id, date"):
        load_ledger(BytesIO(b"txn_id,account_code,cost_centre,debit,credit,description\n"))


def test_empty_files_and_empty_chart_are_rejected():
    with pytest.raises(LoadError, match="could not be read"):
        load_ledger(BytesIO(b""))
    with pytest.raises(LoadError, match="no accounts"):
        load_chart(BytesIO(b"account_code,account_name,account_type,cost_centres\n"))


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        ("", "no lines"),
        ("B1,01/07/2025,Fee,abc,5.00\n", 'row 2: the amount "abc" cannot be read'),
        ("B1,01/07/2025,Fee,5.00,\n", "row 2: the balance is blank"),
        ("B1,31/02/2025,Fee,5.00,5.00\n", "row 2: the date"),
    ],
)
def test_unreadable_bank_lines_are_rejected(lines, message):
    with pytest.raises(LoadError, match=message):
        load_bank(BytesIO(f"{','.join(BANK_COLUMNS)}\n{lines}".encode()))
