"""Load settings from config.toml into a small, typed object."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

# The repo root is one level above this file's folder (src/).
REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = REPO_ROOT / "config.toml"


@dataclass(frozen=True)
class QualityConfig:
    """Thresholds for the Day 2 data-quality checks."""

    stale_min_days: int
    spike_sigma: float
    spike_window: int
    source_diff_pct: float


@dataclass(frozen=True)
class Config:
    """All settings the pipeline needs, in one place."""

    pairs: list[str]
    history_years: int
    db_path: Path
    sample_path: Path
    sample_days: int
    quality: QualityConfig


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> Config:
    """Read config.toml and turn relative paths into paths under the repo root."""
    with open(path, "rb") as f:
        raw = tomllib.load(f)

    pairs = [p.upper() for p in raw["data"]["pairs"]]
    for pair in pairs:
        # Every pair must be two 3-letter currency codes, e.g. GBPUSD.
        if len(pair) != 6 or not pair.isalpha():
            raise ValueError(f"Bad pair in config: {pair!r}")

    return Config(
        pairs=pairs,
        history_years=int(raw["data"]["history_years"]),
        db_path=REPO_ROOT / raw["storage"]["db_path"],
        sample_path=REPO_ROOT / raw["sample"]["path"],
        sample_days=int(raw["sample"]["days"]),
        quality=QualityConfig(
            stale_min_days=int(raw["quality"]["stale_min_days"]),
            spike_sigma=float(raw["quality"]["spike_sigma"]),
            spike_window=int(raw["quality"]["spike_window"]),
            source_diff_pct=float(raw["quality"]["source_diff_pct"]),
        ),
    )
