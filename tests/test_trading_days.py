from datetime import date

import pandas as pd

from src.trading_days import check_row_counts, expected_days, target_holidays

START, END = date(2025, 4, 14), date(2025, 4, 25)  # two weeks around Easter 2025


def _rows(dates: list[pd.Timestamp], source: str, pair: str = "GBPUSD") -> pd.DataFrame:
    return pd.DataFrame({"date": dates, "pair": pair, "source": source, "close": 1.0})


def test_target_holidays_include_easter_2025() -> None:
    hols = target_holidays(date(2025, 1, 1), date(2025, 12, 31))
    assert pd.Timestamp("2025-04-18") in hols  # Good Friday
    assert pd.Timestamp("2025-04-21") in hols  # Easter Monday
    assert len(hols) == 6


def test_ecb_expected_days_skip_holidays() -> None:
    # 10 weekdays minus Good Friday and Easter Monday
    assert len(expected_days("ecb", START, END)) == 8
    assert len(expected_days("yfinance", START, END)) == 10


def test_complete_data_passes() -> None:
    rates = pd.concat(
        [
            _rows(list(expected_days("ecb", START, END)), "ecb"),
            _rows(list(expected_days("yfinance", START, END)), "yfinance"),
        ]
    )
    result = check_row_counts(rates, ["GBPUSD"], START, END)
    assert result["passed"].all()


def test_yahoo_may_skip_a_holiday_but_not_a_normal_day() -> None:
    all_days = list(expected_days("yfinance", START, END))
    skip_holiday = [d for d in all_days if d != pd.Timestamp("2025-04-18")]
    skip_normal = [d for d in all_days if d != pd.Timestamp("2025-04-16")]

    ok = check_row_counts(_rows(skip_holiday, "yfinance"), ["GBPUSD"], START, END)
    bad = check_row_counts(_rows(skip_normal, "yfinance"), ["GBPUSD"], START, END)

    assert ok.set_index("source").loc["yfinance", "passed"]
    assert not bad.set_index("source").loc["yfinance", "passed"]


def test_ecb_missing_day_fails() -> None:
    days = list(expected_days("ecb", START, END))[1:]
    result = check_row_counts(_rows(days, "ecb"), ["GBPUSD"], START, END).set_index("source")
    assert not result.loc["ecb", "passed"]
    assert result.loc["ecb", "missing"] == [date(2025, 4, 14)]


def test_weekend_row_fails() -> None:
    days = list(expected_days("yfinance", START, END)) + [pd.Timestamp("2025-04-19")]  # Saturday
    result = check_row_counts(_rows(days, "yfinance"), ["GBPUSD"], START, END).set_index("source")
    assert not result.loc["yfinance", "passed"]
    assert result.loc["yfinance", "extra"] == [date(2025, 4, 19)]
