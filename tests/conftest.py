from pathlib import Path

import pytest

from dq_recon.loaders import CHART_FILE, LEDGER_FILE, load_chart, load_ledger

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "data" / "sample"


@pytest.fixture
def ledger():
    return load_ledger(SAMPLE_DIR / LEDGER_FILE)


@pytest.fixture
def chart():
    return load_chart(SAMPLE_DIR / CHART_FILE)
