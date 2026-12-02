"""Which days should have a price, and does each source have them?

This is the Day 1 check: "row counts match the trading days".

- ECB: publishes on TARGET business days, i.e. weekdays except
  1 Jan, Good Friday, Easter Monday, 1 May, 25 Dec and 26 Dec.
  We expect an exact match.
- yfinance: FX trades every weekday, but Yahoo skips some market holidays
  and not others (e.g. it skipped Easter 2025 but kept Easter 2026).
  So we expect every weekday, and accept a missing day only if it is one of
  those holidays. Anything else missing, or any weekend row, fails.
  ASSUMPTION: treating these holidays as acceptable gaps for Yahoo is our
  choice, not a published Yahoo rule.
"""

from __future__ import annotations

from datetime import date

import pandas as pd
from pandas.tseries.holiday import EasterMonday, GoodFriday

from src.fetch import ECB_SOURCE, YF_SOURCE


def weekdays(start: date, end: date) -> pd.DatetimeIndex:
    """Every Monday to Friday from start to end, inclusive."""
    return pd.bdate_range(start, end)


def target_holidays(start: date, end: date) -> pd.DatetimeIndex:
    """The six fixed TARGET (euro payment system) holidays that fall in the window."""
    days: list[pd.Timestamp] = []
    for year in range(pd.Timestamp(start).year, pd.Timestamp(end).year + 1):
        for month, day in [(1, 1), (5, 1), (12, 25), (12, 26)]:
            days.append(pd.Timestamp(year, month, day))
        # Easter moves every year; pandas knows the dates.
        days += list(GoodFriday.dates(f"{year}-01-01", f"{year}-12-31"))
        days += list(EasterMonday.dates(f"{year}-01-01", f"{year}-12-31"))
    idx = pd.DatetimeIndex(sorted(set(days)))
    return idx[(idx >= pd.Timestamp(start)) & (idx <= pd.Timestamp(end))]


def expected_days(source: str, start: date, end: date) -> pd.DatetimeIndex:
    """The days a source should publish a rate."""
    all_weekdays = weekdays(start, end)
    if source == ECB_SOURCE:
        return all_weekdays.difference(target_holidays(start, end))
    if source == YF_SOURCE:
        return all_weekdays
    raise ValueError(f"Unknown source: {source}")


def check_row_counts(rates: pd.DataFrame, pairs: list[str], start: date, end: date) -> pd.DataFrame:
    """Compare actual dates with expected dates for every (pair, source).

    Returns one row per (pair, source) with: rows, expected, missing dates,
    extra dates, and passed (True/False).
    """
    holidays = set(target_holidays(start, end))
    window = rates[(rates["date"] >= pd.Timestamp(start)) & (rates["date"] <= pd.Timestamp(end))]

    results = []
    for source in [YF_SOURCE, ECB_SOURCE]:
        expected = set(expected_days(source, start, end))
        for pair in pairs:
            have = set(window.loc[(window["pair"] == pair) & (window["source"] == source), "date"])
            missing = sorted(expected - have)
            extra = sorted(have - expected)
            if source == YF_SOURCE:
                # Yahoo may skip market holidays; only unexplained gaps count.
                unexplained = [d for d in missing if d not in holidays]
                passed = not unexplained and not extra
            else:
                passed = not missing and not extra
            results.append(
                {
                    "pair": pair,
                    "source": source,
                    "rows": len(have),
                    "expected": len(expected),
                    "missing": [d.date() for d in missing],
                    "extra": [d.date() for d in extra],
                    "passed": passed,
                }
            )
    return pd.DataFrame(results)
