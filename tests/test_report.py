import pandas as pd

from src.report import summary_line


def _rates() -> pd.DataFrame:
    days = pd.to_datetime(["2026-11-30", "2026-12-01"])
    return pd.DataFrame(
        {"date": list(days) * 2, "pair": ["GBPUSD"] * 2 + ["USDJPY"] * 2, "source": "ecb", "close": 1.0}
    )


def _issues(rows: list[tuple[str, str, str]]) -> pd.DataFrame:
    return pd.DataFrame(
        [{"date": pd.Timestamp(d), "pair": p, "source": "ecb", "check": c, "detail": ""} for d, p, c in rows],
        columns=["date", "pair", "source", "check", "detail"],
    )


def test_all_clear() -> None:
    line = summary_line(_rates(), _issues([]))
    assert line == (
        "Data checked up to Tue 1 Dec 2026 for 2 pairs from 1 source. "
        "No issues on the latest day. No issues in the last 30 days."
    )


def test_issues_today_and_recent() -> None:
    issues = _issues([("2026-12-01", "USDJPY", "spike"), ("2026-11-20", "GBPUSD", "spike"),
                      ("2026-11-25", "GBPUSD", "source_difference")])
    line = summary_line(_rates(), issues)
    assert "1 issue on the latest day (USDJPY): please check." in line
    assert "3 issues in the last 30 days: 2 spikes, 1 source difference." in line


def test_old_issues_are_not_recent() -> None:
    line = summary_line(_rates(), _issues([("2026-06-01", "GBPUSD", "spike")]))
    assert "No issues in the last 30 days." in line


def test_no_data() -> None:
    assert "No data loaded yet" in summary_line(_rates().iloc[0:0], _issues([]))
