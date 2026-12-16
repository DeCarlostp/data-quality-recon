from datetime import date

from dq_recon.period import main_financial_year

TODAY = date(2026, 12, 16)


def test_uses_the_financial_year_most_dates_fall_in():
    dates = ["30/06/2025", "01/07/2025", "30/06/2026", "", "not a date", "01/12/9999"]
    period = main_financial_year(dates, TODAY)
    assert (period.start, period.end) == (date(2025, 7, 1), date(2026, 6, 30))


def test_uses_the_current_financial_year_when_there_are_no_dates():
    assert main_financial_year([], TODAY).start == date(2026, 7, 1)
