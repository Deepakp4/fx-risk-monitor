"""Day 2: data-quality checks on the stored FX rates.

Four checks, each returning a table of issues with the same columns:

    date, pair, source, check, detail

1. missing_days      - a trading day with no price (uses the Day 1 calendars)
2. stale_prices      - the same close on N+ trading days in a row (default 3)
3. spikes            - a daily move above K x the recent volatility (default 5x)
4. source_differences- Yahoo and ECB disagree by more than a tolerance (default 1%)

Run on the real data with:  python -m src.quality
"""

from __future__ import annotations

import sys
from datetime import date

import numpy as np
import pandas as pd

from src.config import QualityConfig, load_config
from src.fetch import ECB_SOURCE, YF_SOURCE
from src.storage import connect, load_rates, save_issues
from src.trading_days import check_row_counts, target_holidays

ISSUE_COLUMNS = ["date", "pair", "source", "check", "detail"]


def _empty_issues() -> pd.DataFrame:
    return pd.DataFrame(columns=ISSUE_COLUMNS)


def _series(rates: pd.DataFrame, pair: str, source: str) -> pd.Series:
    """One pair from one source as a date-indexed Series of closes, oldest first."""
    rows = rates[(rates["pair"] == pair) & (rates["source"] == source)]
    return rows.set_index("date")["close"].sort_index()


# ------------------------------------------------------------ 1. missing days


def missing_days(rates: pd.DataFrame, pairs: list[str], start: date, end: date) -> pd.DataFrame:
    """Trading days with no price.

    Reuses the Day 1 calendars: ECB must have every TARGET business day; Yahoo
    must have every weekday, except that skipping a TARGET holiday is accepted
    (agreed rule, because Yahoo's own holiday handling is inconsistent).
    """
    report = check_row_counts(rates, pairs, start, end)
    holidays_ok = {d.date() for d in target_holidays(start, end)}

    issues = []
    for r in report.itertuples():
        for day in r.missing:
            if r.source == YF_SOURCE and day in holidays_ok:
                continue  # accepted holiday gap, not an issue
            issues.append(
                {
                    "date": pd.Timestamp(day),
                    "pair": r.pair,
                    "source": r.source,
                    "check": "missing_day",
                    "detail": "no price on a trading day",
                }
            )
    return pd.DataFrame(issues, columns=ISSUE_COLUMNS) if issues else _empty_issues()


# ------------------------------------------------------------ 2. stale prices


def stale_prices(rates: pd.DataFrame, min_days: int) -> pd.DataFrame:
    """Runs of the exact same close on `min_days` or more trading days in a row.

    A real FX rate moves every day, so a repeated price usually means the feed
    stopped updating and someone copied yesterday forward.
    One issue is reported per run, dated on the day the run reaches `min_days`.
    """
    issues = []
    for (pair, source), group in rates.groupby(["pair", "source"]):
        s = _series(group, pair, source).round(8)  # ignore floating-point dust
        # Give each run of identical values its own id: a new run starts whenever the value changes.
        run_id = (s != s.shift()).cumsum()
        for _, run in s.groupby(run_id):
            if len(run) >= min_days:
                issues.append(
                    {
                        "date": run.index[min_days - 1],
                        "pair": pair,
                        "source": source,
                        "check": "stale_price",
                        "detail": (
                            f"close {run.iloc[0]:g} unchanged for {len(run)} days "
                            f"({run.index[0].date()} to {run.index[-1].date()})"
                        ),
                    }
                )
    return pd.DataFrame(issues, columns=ISSUE_COLUMNS) if issues else _empty_issues()


# ------------------------------------------------------------------ 3. spikes


def spikes(rates: pd.DataFrame, sigma: float, window: int) -> pd.DataFrame:
    """Daily moves bigger than `sigma` times the recent volatility.

    - Move = log return, log(today / yesterday). Log returns are symmetric for
      up and down moves and are the usual choice in risk work.
    - Recent volatility = standard deviation of the previous `window` moves.
      It is shifted by one day so today's move is not part of its own yardstick
      (otherwise a big spike would inflate the volatility and hide itself).
    - The first `window` days of each series can't be checked, as there's no history yet.
    """
    issues = []
    for (pair, source), group in rates.groupby(["pair", "source"]):
        s = _series(group, pair, source)
        moves = np.log(s / s.shift(1))
        recent_vol = moves.rolling(window, min_periods=window).std().shift(1)
        ratio = (moves.abs() / recent_vol).dropna()
        for day, r in ratio[ratio > sigma].items():
            issues.append(
                {
                    "date": day,
                    "pair": pair,
                    "source": source,
                    "check": "spike",
                    "detail": f"move {moves[day] * 100:+.2f}% is {r:.1f}x recent volatility",
                }
            )
    return pd.DataFrame(issues, columns=ISSUE_COLUMNS) if issues else _empty_issues()


# ------------------------------------------------------ 4. source differences


def _side_by_side(rates: pd.DataFrame) -> pd.DataFrame:
    """Yahoo and ECB closes in two columns, one row per (date, pair) where both have a price.

    Returns an empty table if either source is absent, so callers can bail out early.
    """
    both = rates.pivot_table(index=["date", "pair"], columns="source", values="close")
    if YF_SOURCE not in both.columns or ECB_SOURCE not in both.columns:
        return pd.DataFrame(columns=[YF_SOURCE, ECB_SOURCE])
    return both.dropna(subset=[YF_SOURCE, ECB_SOURCE])


def source_gap_pct(rates: pd.DataFrame) -> pd.Series:
    """Yahoo / ECB - 1, in percent, for every (date, pair) where both sources have a price.

    Shared by the source-difference check and the README chart, so both use the same maths.
    """
    both = _side_by_side(rates)
    if both.empty:
        return pd.Series(dtype=float, name="gap_pct")
    gap = (both[YF_SOURCE] / both[ECB_SOURCE] - 1) * 100
    return gap.rename("gap_pct")


def source_differences(rates: pd.DataFrame, tolerance_pct: float) -> pd.DataFrame:
    """Days where Yahoo and ECB disagree by more than `tolerance_pct` percent.

    Only days where both sources have a price are compared (a missing price is
    the missing-days check's job). Difference = Yahoo / ECB - 1, so +1% means
    Yahoo is 1% higher.
    """
    both = _side_by_side(rates)
    if both.empty:
        return _empty_issues()
    diff_pct = source_gap_pct(rates)

    issues = []
    for (day, pair), d in diff_pct[diff_pct.abs() > tolerance_pct].items():
        issues.append(
            {
                "date": day,
                "pair": pair,
                "source": "both",
                "check": "source_difference",
                "detail": (
                    f"yfinance {both.loc[(day, pair), YF_SOURCE]:.5f} vs "
                    f"ecb {both.loc[(day, pair), ECB_SOURCE]:.5f} ({d:+.2f}%)"
                ),
            }
        )
    return pd.DataFrame(issues, columns=ISSUE_COLUMNS) if issues else _empty_issues()


# ------------------------------------------------------------- all together


def run_all_checks(
    rates: pd.DataFrame, pairs: list[str], start: date, end: date, q: QualityConfig
) -> pd.DataFrame:
    """Run every check on the window start..end and return one combined issue table."""
    window = rates[(rates["date"] >= pd.Timestamp(start)) & (rates["date"] <= pd.Timestamp(end))]
    results = [
        missing_days(window, pairs, start, end),
        stale_prices(window, q.stale_min_days),
        spikes(window, q.spike_sigma, q.spike_window),
        source_differences(window, q.source_diff_pct),
    ]
    results = [r for r in results if not r.empty]
    if not results:
        return _empty_issues()
    issues = pd.concat(results, ignore_index=True)
    issues["date"] = pd.to_datetime(issues["date"])
    return issues.sort_values(["date", "check", "pair"]).reset_index(drop=True)


def main() -> int:
    cfg = load_config()
    con = connect(cfg.db_path)
    rates = load_rates(con)
    if rates.empty:
        print("No rates stored yet. Run `python -m src.load` first.")
        return 1
    start, end = rates["date"].min().date(), rates["date"].max().date()
    issues = run_all_checks(rates, cfg.pairs, start, end, cfg.quality)
    save_issues(con, issues)

    print(f"Checked {len(rates)} rows, {start} to {end}")
    print()
    counts = issues.groupby("check").size() if not issues.empty else pd.Series(dtype=int)
    for check in ["missing_day", "stale_price", "spike", "source_difference"]:
        print(f"  {check:<18} {int(counts.get(check, 0)):>4} issues")
    print()
    if not issues.empty:
        print("Most recent 10 issues:")
        for r in issues.tail(10).itertuples():
            print(f"  {r.date.date()}  {r.pair}  {r.source:<8}  {r.check:<17}  {r.detail}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
