from pathlib import Path

import generate_sample
from streamlit.testing.v1 import AppTest

from dq_recon.rules import RULES

APP = Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"


def test_sample_data_shows_counts_and_exceptions():
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not app.exception
    seeded = [error.rule for error in generate_sample.generate().seeded]
    assert [int(metric.value) for metric in app.metric] == [seeded.count(r.name) for r in RULES]
    assert len(app.dataframe[0].value) == len(seeded)


def test_upload_mode_asks_for_files():
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    app.radio[0].set_value("Upload my own CSVs").run()
    assert not app.exception
    assert "Upload both files" in app.info[0].value
