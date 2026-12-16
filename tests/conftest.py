from datetime import date
from pathlib import Path

import pytest

from dq_recon.loaders import (
    BANK_FILE,
    CHART_FILE,
    LEDGER_FILE,
    load_bank,
    load_chart,
    load_ledger,
)
from dq_recon.period import Period

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "data" / "sample"


@pytest.fixture
def ledger():
    return load_ledger(SAMPLE_DIR / LEDGER_FILE)


@pytest.fixture
def chart():
    return load_chart(SAMPLE_DIR / CHART_FILE)


@pytest.fixture
def bank():
    return load_bank(SAMPLE_DIR / BANK_FILE)


@pytest.fixture
def period():
    return Period(date(2025, 7, 1), date(2026, 6, 30), today=date(2026, 6, 30))
