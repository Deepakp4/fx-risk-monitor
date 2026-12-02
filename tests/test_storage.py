from pathlib import Path

import pandas as pd

from src.storage import connect, load_rates, row_counts, save_rates


def _rates(close: float) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-11-30", "2026-12-01"]),
            "pair": ["GBPUSD", "GBPUSD"],
            "source": ["ecb", "ecb"],
            "close": [close, close + 0.01],
        }
    )


def test_save_and_load_round_trip(tmp_path: Path) -> None:
    con = connect(tmp_path / "test.duckdb")
    assert save_rates(con, _rates(1.30)) == 2
    out = load_rates(con, source="ecb", pair="GBPUSD")
    assert list(out["close"]) == [1.30, 1.31]


def test_rerun_replaces_instead_of_duplicating(tmp_path: Path) -> None:
    con = connect(tmp_path / "test.duckdb")
    save_rates(con, _rates(1.30))
    save_rates(con, _rates(1.25))  # same dates again, new prices
    out = load_rates(con)
    assert len(out) == 2
    assert out["close"].iloc[0] == 1.25


def test_row_counts(tmp_path: Path) -> None:
    con = connect(tmp_path / "test.duckdb")
    save_rates(con, _rates(1.30))
    counts = row_counts(con)
    assert counts.loc[0, "rows"] == 2
