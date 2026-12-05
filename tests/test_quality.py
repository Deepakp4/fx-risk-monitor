"""Day 2 check from PLAN.md: plant one of each problem in fake data; every one is caught."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from src.config import QualityConfig
from src.quality import (
    missing_days,
    run_all_checks,
    source_differences,
    source_gap_pct,
    spikes,
    stale_prices,
)
from src.trading_days import expected_days

# Summer 2025 has no TARGET holidays, so both sources should have every weekday.
START, END = date(2025, 6, 2), date(2025, 8, 29)
PAIRS = ["GBPUSD", "USDJPY", "EURUSD"]
Q = QualityConfig(stale_min_days=3, spike_sigma=5.0, spike_window=20, source_diff_pct=1.0)


def clean_rates(seed: int = 7) -> pd.DataFrame:
    """Fake but realistic data: a random walk with 0.5% daily moves per pair.

    The ECB copy sits within about 0.1% of Yahoo, like the real sources do.
    """
    rng = np.random.default_rng(seed)
    days = expected_days("yfinance", START, END)
    frames = []
    for pair, level in zip(PAIRS, [1.30, 150.0, 1.10]):
        yf_close = level * np.exp(np.cumsum(rng.normal(0, 0.005, len(days))))
        ecb_close = yf_close * (1 + rng.normal(0, 0.001, len(days)))
        frames.append(pd.DataFrame({"date": days, "pair": pair, "source": "yfinance", "close": yf_close}))
        frames.append(pd.DataFrame({"date": days, "pair": pair, "source": "ecb", "close": ecb_close}))
    return pd.concat(frames, ignore_index=True)


def _set(rates: pd.DataFrame, day: str, pair: str, source: str, value: float) -> None:
    mask = (rates["date"] == pd.Timestamp(day)) & (rates["pair"] == pair) & (rates["source"] == source)
    rates.loc[mask, "close"] = value


def _get(rates: pd.DataFrame, day: str, pair: str, source: str) -> float:
    mask = (rates["date"] == pd.Timestamp(day)) & (rates["pair"] == pair) & (rates["source"] == source)
    return float(rates.loc[mask, "close"].iloc[0])


def test_clean_data_has_no_issues() -> None:
    assert run_all_checks(clean_rates(), PAIRS, START, END, Q).empty


def test_every_planted_problem_is_caught() -> None:
    rates = clean_rates()

    # 1. Missing day: delete GBPUSD from the ECB on Wed 16 July.
    rates = rates[
        ~((rates["date"] == "2025-07-16") & (rates["pair"] == "GBPUSD") & (rates["source"] == "ecb"))
    ].copy()

    # 2. Stale price: Yahoo GBPUSD copies 4 Aug's close forward to 5 and 6 Aug.
    frozen = _get(rates, "2025-08-04", "GBPUSD", "yfinance")
    for day in ["2025-08-05", "2025-08-06"]:
        _set(rates, day, "GBPUSD", "yfinance", frozen)
    # Keep the ECB copy close by, so the stale run doesn't also trip the source check.
    for day in ["2025-08-05", "2025-08-06"]:
        _set(rates, day, "GBPUSD", "ecb", frozen * 1.0005)

    # 3. Spike: ECB USDJPY jumps 5% for one day (about 10x the 0.5% daily moves).
    _set(rates, "2025-07-22", "USDJPY", "ecb", _get(rates, "2025-07-22", "USDJPY", "ecb") * 1.05)

    # 4. Source difference: Yahoo EURUSD 1.5% above the ECB on one day.
    _set(rates, "2025-08-12", "EURUSD", "yfinance", _get(rates, "2025-08-12", "EURUSD", "ecb") * 1.015)

    issues = run_all_checks(rates, PAIRS, START, END, Q)
    caught = set(zip(issues["date"].dt.strftime("%Y-%m-%d"), issues["pair"], issues["source"], issues["check"]))

    assert ("2025-07-16", "GBPUSD", "ecb", "missing_day") in caught
    assert ("2025-08-06", "GBPUSD", "yfinance", "stale_price") in caught
    assert ("2025-07-22", "USDJPY", "ecb", "spike") in caught
    assert ("2025-08-12", "EURUSD", "both", "source_difference") in caught


# ---- smaller tests, one behaviour each


def _one_series(closes: list[float], source: str = "yfinance") -> pd.DataFrame:
    days = pd.bdate_range("2025-06-02", periods=len(closes))
    return pd.DataFrame({"date": days, "pair": "GBPUSD", "source": source, "close": closes})


def test_two_repeats_are_not_stale_but_three_are() -> None:
    assert stale_prices(_one_series([1.0, 1.1, 1.1, 1.2]), min_days=3).empty
    issues = stale_prices(_one_series([1.0, 1.1, 1.1, 1.1, 1.2]), min_days=3)
    assert len(issues) == 1
    assert "unchanged for 3 days" in issues.loc[0, "detail"]


def test_long_stale_run_is_reported_once() -> None:
    issues = stale_prices(_one_series([1.0] + [1.1] * 7 + [1.2]), min_days=3)
    assert len(issues) == 1
    assert "unchanged for 7 days" in issues.loc[0, "detail"]


def test_spike_is_judged_against_previous_days_only() -> None:
    # 20 small alternating moves, then one 3% jump.
    closes = [1.0 * (1.001 if i % 2 else 0.999) for i in range(21)] + [1.03]
    issues = spikes(_one_series(closes), sigma=5.0, window=20)
    assert list(issues["date"]) == [pd.bdate_range("2025-06-02", periods=22)[-1]]


def test_no_spike_check_without_enough_history() -> None:
    # A huge move on day 3 can't be judged: there are not 20 earlier moves yet.
    assert spikes(_one_series([1.0, 1.0, 2.0, 2.0]), sigma=5.0, window=20).empty


def test_source_difference_sign_and_threshold() -> None:
    rates = pd.concat([_one_series([1.000, 1.000]), _one_series([1.000, 0.985], source="ecb")])
    issues = source_differences(rates, tolerance_pct=1.0)
    assert len(issues) == 1
    assert "(+1.52%)" in issues.loc[0, "detail"]  # Yahoo above ECB -> positive


def test_source_gap_pct_matches_hand_calculation() -> None:
    # Day 1: same price -> 0%. Day 2: 1.000 / 0.985 - 1 = +1.523%.
    rates = pd.concat([_one_series([1.000, 1.000]), _one_series([1.000, 0.985], source="ecb")])
    gaps = source_gap_pct(rates)
    assert len(gaps) == 2
    assert gaps.iloc[0] == pytest.approx(0.0)
    assert gaps.iloc[1] == pytest.approx(1.5228, abs=1e-4)


def test_source_gap_pct_is_empty_with_one_source() -> None:
    assert source_gap_pct(_one_series([1.0, 1.0])).empty


def test_source_difference_skips_days_with_one_source() -> None:
    rates = pd.concat([_one_series([1.0, 1.0]), _one_series([1.0], source="ecb")])
    assert source_differences(rates, tolerance_pct=1.0).empty


def test_yahoo_holiday_gap_is_not_a_missing_day() -> None:
    start, end = date(2025, 4, 14), date(2025, 4, 25)  # Easter 2025
    days = [d for d in expected_days("yfinance", start, end) if d != pd.Timestamp("2025-04-18")]
    rates = pd.DataFrame({"date": days, "pair": "GBPUSD", "source": "yfinance", "close": 1.0})
    issues = missing_days(rates, ["GBPUSD"], start, end)
    # Yahoo's Good Friday gap is accepted; only the absent ECB series shows up.
    assert set(issues["source"]) == {"ecb"}


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_clean_data_stays_clean_for_other_seeds(seed: int) -> None:
    assert run_all_checks(clean_rates(seed), PAIRS, START, END, Q).empty
