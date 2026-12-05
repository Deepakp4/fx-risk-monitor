"""README charts: the data behind them is right, and each chart writes a PNG. No network."""

from pathlib import Path

import pandas as pd
import pytest

from src.charts import (
    gaps_by_pair,
    plot_drawdown_hist,
    plot_ruin_fan,
    plot_source_gaps,
    run_ruin_cases,
)

# A small strategy so the tests run fast.
RUIN = {
    "win_rate": 0.45, "reward_risk": 1.5, "n_trades": 50, "ruin_pct": 50.0,
    "compounding": True, "n_sims": 500, "seed": 1,
}


def _rates() -> pd.DataFrame:
    """Two pairs, two days, both sources. Gaps: GBPUSD 0% then +1%, EURUSD -2% then 0%."""
    rows = [
        ("2026-01-05", "GBPUSD", "yfinance", 1.010), ("2026-01-05", "GBPUSD", "ecb", 1.010),
        ("2026-01-06", "GBPUSD", "yfinance", 1.010), ("2026-01-06", "GBPUSD", "ecb", 1.000),
        ("2026-01-05", "EURUSD", "yfinance", 0.980), ("2026-01-05", "EURUSD", "ecb", 1.000),
        ("2026-01-06", "EURUSD", "yfinance", 1.000), ("2026-01-06", "EURUSD", "ecb", 1.000),
    ]
    df = pd.DataFrame(rows, columns=["date", "pair", "source", "close"])
    df["date"] = pd.to_datetime(df["date"])
    return df


def test_gaps_by_pair_groups_and_sorts() -> None:
    gaps = gaps_by_pair(_rates())
    assert list(gaps) == ["EURUSD", "GBPUSD"]
    assert gaps["EURUSD"] == pytest.approx([-2.0, 0.0])
    assert gaps["GBPUSD"] == pytest.approx([0.0, 1.0])


def test_run_ruin_cases_only_bet_size_differs() -> None:
    results = run_ruin_cases(RUIN, [2.0, 5.0])
    assert list(results) == [2.0, 5.0]
    # Same seed and strategy, bigger bets: deeper typical drawdown.
    assert results[5.0].median_max_drawdown > results[2.0].median_max_drawdown


def test_each_chart_writes_a_png(tmp_path: Path) -> None:
    results = run_ruin_cases(RUIN, [2.0, 5.0])
    files = [tmp_path / "fan.png", tmp_path / "dd.png", tmp_path / "gap.png"]
    plot_ruin_fan(results, RUIN, files[0])
    plot_drawdown_hist(results, files[1])
    plot_source_gaps(gaps_by_pair(_rates()), 1.0, "2026-01-05", "2026-01-06", files[2])
    for f in files:
        # Every PNG file starts with the same 8 "magic" bytes.
        assert f.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
