from pathlib import Path

import pytest

from src.config import REPO_ROOT, load_config


def test_repo_config_loads() -> None:
    cfg = load_config()
    assert cfg.pairs == ["GBPUSD", "EURUSD", "USDJPY", "AUDUSD", "USDCAD", "AUDNZD"]
    assert cfg.history_years == 2
    assert cfg.db_path == REPO_ROOT / "data" / "fx.duckdb"
    assert cfg.quality.stale_min_days == 3
    assert cfg.quality.spike_window == 20


def test_bad_pair_is_rejected(tmp_path: Path) -> None:
    bad = tmp_path / "config.toml"
    bad.write_text(
        '[data]\npairs = ["GBPUS"]\nhistory_years = 2\n'
        '[storage]\ndb_path = "x.duckdb"\n'
        '[sample]\npath = "s.csv"\ndays = 10\n'
        '[quality]\nstale_min_days = 3\nspike_sigma = 5\nspike_window = 20\nsource_diff_pct = 1\n'
    )
    with pytest.raises(ValueError):
        load_config(bad)
