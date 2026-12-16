from collections import Counter
from datetime import date
from pathlib import Path

import generate_sample
from streamlit.testing.v1 import AppTest

from dq_recon.rules import RULES

APP = Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"


def test_sample_data_shows_counts_and_exceptions():
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not app.exception
    seeded = [error.rule for error in generate_sample.generate().seeded]
    counts = [int(metric.value) for metric in app.metric]
    assert counts[: len(RULES)] == [seeded.count(rule.name) for rule in RULES]
    assert len(app.dataframe[0].value) == len(seeded)


def test_sample_data_shows_the_reconciliation():
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    seeded = [item.status for item in generate_sample.generate().seeded_recon]
    counts = {metric.label: int(metric.value) for metric in app.metric}
    assert {status: counts[status] for status in set(seeded)} == Counter(seeded)
    assert len(app.dataframe[1].value) == len(seeded)
    assert "The totals reconcile" in app.success[0].value


def test_period_can_be_changed():
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    before = int(app.metric[4].value)
    app.date_input[1].set_value(date(2025, 9, 30)).run()
    assert not app.exception
    assert int(app.metric[4].value) > before
    app.date_input[1].set_value(date(2025, 6, 1)).run()
    assert "starts after it ends" in app.error[0].value


def test_upload_mode_asks_for_files():
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    app.radio[0].set_value("Upload my own CSVs").run()
    assert not app.exception
    assert "Upload all three files" in app.info[0].value
