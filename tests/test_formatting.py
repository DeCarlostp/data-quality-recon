import pytest

from dq_recon.formatting import format_date, format_money


@pytest.mark.parametrize(
    ("text", "shown"),
    [("1234.5", "$1,234.50"), ("-2", "-$2.00"), ("$1,000", "$1,000.00"), ("", ""), ("abc", "abc")],
)
def test_format_money(text, shown):
    assert format_money(text) == shown


def test_format_date():
    assert format_date("2025-07-01") == "01/07/2025"
    assert format_date("01/07/2025") == "01/07/2025"
    assert format_date("01/07/0025") == "01/07/0025"
