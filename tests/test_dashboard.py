"""Smoke test: the dashboard runs from a fresh clone (CSV sample only) without errors."""

import os

from streamlit.testing.v1 import AppTest


def test_dashboard_runs_on_sample_data() -> None:
    os.environ["FX_DATA"] = "sample"  # don't depend on a local database
    try:
        at = AppTest.from_file("../app/dashboard.py", default_timeout=60).run()
    finally:
        del os.environ["FX_DATA"]
    assert not at.exception
    assert at.title[0].value == "FX Risk & Data-Quality Monitor"
    assert "Data checked up to" in at.info[0].value
