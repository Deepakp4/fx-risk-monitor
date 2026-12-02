"""Plain-English summary of the latest data-quality results.

The morning dashboard (and later the scheduled report) opens with one or two
sentences a manager can read in five seconds.
"""

from __future__ import annotations

import pandas as pd

CHECK_NAMES = {
    "missing_day": "missing day",
    "stale_price": "stale price",
    "spike": "spike",
    "source_difference": "source difference",
}


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def summary_line(rates: pd.DataFrame, issues: pd.DataFrame, recent_days: int = 30) -> str:
    """E.g. 'Data checked up to Tue 1 Dec 2026 for 6 pairs from 2 sources. No issues on the
    latest day. 3 issues in the last 30 days: 2 spikes, 1 source difference.'"""
    if rates.empty:
        return "No data loaded yet. Run `python -m src.load` first."

    latest = rates["date"].max()
    n_pairs = rates["pair"].nunique()
    n_sources = rates["source"].nunique()
    parts = [
        # latest.day avoids "%-d", which only works on Linux and macOS, not Windows.
        f"Data checked up to {latest:%a} {latest.day} {latest:%b %Y} for {_plural(n_pairs, 'pair')} "
        f"from {_plural(n_sources, 'source')}."
    ]

    today = issues[issues["date"] == latest] if not issues.empty else issues
    if today.empty:
        parts.append("No issues on the latest day.")
    else:
        pairs = ", ".join(sorted(today["pair"].unique()))
        parts.append(f"{_plural(len(today), 'issue')} on the latest day ({pairs}): please check.")

    cutoff = latest - pd.Timedelta(days=recent_days)
    recent = issues[issues["date"] > cutoff] if not issues.empty else issues
    if recent.empty:
        parts.append(f"No issues in the last {recent_days} days.")
    else:
        counts = recent["check"].value_counts()
        detail = ", ".join(_plural(int(n), CHECK_NAMES.get(c, c)) for c, n in counts.items())
        parts.append(f"{_plural(len(recent), 'issue')} in the last {recent_days} days: {detail}.")
    return " ".join(parts)
