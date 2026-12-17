from collections import Counter
from datetime import date
from pathlib import Path

import generate_sample
import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"
SAMPLE = generate_sample.generate()


@pytest.fixture
def app():
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not app.exception
    return app


def metrics(app):
    return {metric.label: metric.value for metric in app.metric}


def test_summary_comes_first(app):
    assert [(metric.label, metric.value) for metric in app.metric][:3] == [
        ("Total exceptions", "40"),
        ("Matched", "154"),
        ("Unexplained difference", "$0.00"),
    ]
    assert app.download_button[0].label == "Download Excel report"
    assert [tab.label for tab in app.tabs] == ["Exceptions", "Reconciliation"]


def test_sample_data_shows_every_exception(app):
    assert len(app.dataframe[0].value) == len(SAMPLE.seeded)


def test_exceptions_filter_by_rule_and_severity(app):
    app.multiselect[0].set_value(["Duplicate transaction ID"]).run()
    assert set(app.dataframe[0].value["rule"]) == {"Duplicate transaction ID"}
    assert len(app.dataframe[0].value) == 5

    app.multiselect[1].set_value(["warning"]).run()
    assert "No exceptions match" in app.info[0].value

    app.multiselect[0].set_value([]).run()
    assert not app.exception
    assert set(app.dataframe[0].value["severity"]) == {"Warning"}
    assert len(app.dataframe[0].value) == 5


def test_sample_data_shows_the_reconciliation(app):
    seeded = Counter(item.status for item in SAMPLE.seeded_recon)
    assert {status: int(metrics(app)[status]) for status in seeded} == seeded
    assert len(app.dataframe[1].value) == len(SAMPLE.seeded_recon)
    assert "The totals reconcile" in app.success[0].value


def test_period_can_be_changed(app):
    app.date_input[1].set_value(date(2025, 9, 30)).run()
    assert not app.exception
    assert int(metrics(app)["Total exceptions"]) > 40
    app.date_input[1].set_value(date(2025, 6, 1)).run()
    assert "starts after it ends" in app.error[0].value


def test_no_cash_account_still_shows_exceptions(monkeypatch):
    monkeypatch.setattr("dq_recon.recon.find_cash_account", lambda chart: None)
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not app.exception
    assert list(metrics(app)) == ["Total exceptions"]
    assert len(app.dataframe[0].value) == len(SAMPLE.seeded)
    assert not app.download_button


def test_upload_mode_asks_for_files(app):
    app.radio[0].set_value("Upload my own CSVs").run()
    assert not app.exception
    assert "Upload all three files" in app.info[0].value
