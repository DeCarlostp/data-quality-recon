"""Show dates and money the Australian way. Values that cannot be read are left as they are."""

from datetime import datetime
from decimal import Decimal, InvalidOperation


def format_money(text: str) -> str:
    try:
        amount = Decimal(text.replace(",", "").replace("$", ""))
    except InvalidOperation:
        return text
    if not amount.is_finite():
        return text
    sign = "-" if amount < 0 else ""
    return f"{sign}${abs(amount):,.2f}"


def format_date(text: str) -> str:
    try:
        return datetime.strptime(text, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return text
