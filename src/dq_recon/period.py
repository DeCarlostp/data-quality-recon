"""The reporting period that ledger dates are checked against."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from dq_recon.formatting import parse_date

QUEENSLAND = timezone(timedelta(hours=10))  # no daylight saving; the cloud server runs on UTC


@dataclass(frozen=True)
class Period:
    start: date
    end: date
    today: date  # passed in, so the checks give the same answer in tests on any day


def today_in_queensland() -> date:
    return datetime.now(QUEENSLAND).date()


def main_financial_year(dates: Iterable[str], today: date) -> Period:
    """The financial year (1 July to 30 June) that most of the dates fall in."""
    days = [day for day in map(parse_date, dates) if day and 1900 <= day.year <= 2100]
    years = Counter(_starting_year(day) for day in days or [today])
    year = years.most_common(1)[0][0]
    return Period(date(year, 7, 1), date(year + 1, 6, 30), today)


def _starting_year(day: date) -> int:
    return day.year if day.month >= 7 else day.year - 1
