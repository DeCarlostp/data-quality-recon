"""Read and show dates and money the Australian way."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation

DATE_FORMATS = ("%d/%m/%Y", "%Y-%m-%d")
LARGEST_AMOUNT = Decimal("1e15")


def parse_money(text: str) -> Decimal | None:
    """The amount, or None if the text is not a sensible number."""
    try:
        amount = Decimal(text.replace(",", "").replace("$", ""))
    except InvalidOperation:
        return None
    return amount if amount.is_finite() and abs(amount) < LARGEST_AMOUNT else None


def parse_date(text: str) -> date | None:
    """The date, or None if the text is not DD/MM/YYYY or YYYY-MM-DD."""
    for date_format in DATE_FORMATS:
        try:
            return datetime.strptime(text, date_format).date()
        except ValueError:
            continue
    return None


def format_money(value: str | Decimal | None) -> str:
    """Text that cannot be read as money is left as it is."""
    if value is None:
        return ""
    amount = parse_money(value) if isinstance(value, str) else value
    if amount is None:
        return value
    sign = "-" if amount < 0 else ""
    return f"{sign}${abs(amount):,.2f}"


def format_date(value: str | date | None) -> str:
    """Text that cannot be read as a date is left as it is."""
    if value is None:
        return ""
    day = parse_date(value) if isinstance(value, str) else value
    # Not %Y: on Linux it shows the year 0025 as 25, which hides a mistyped year.
    return value if day is None else f"{day:%d/%m}/{day.year:04d}"
