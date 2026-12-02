"""The Day 1 command: fetch both sources, store them, check row counts.

Usage (from the repo root):

    python -m src.load               # fetch 2 years live, save to DuckDB, refresh the CSV sample
    python -m src.load --from-sample # offline: load the committed CSV sample instead

Exit code 0 means every (pair, source) passed the trading-day check.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta, timezone

import pandas as pd

from src.config import Config, load_config
from src.fetch import ECB_SOURCE, YF_SOURCE, fetch_ecb, fetch_yfinance
from src.storage import RATE_COLUMNS, connect, load_rates, save_rates
from src.trading_days import check_row_counts


def default_window(history_years: int, today: date | None = None) -> tuple[date, date]:
    """From `history_years` ago up to yesterday.

    We stop at yesterday because today's Yahoo bar is still moving and the ECB
    may not have published yet.
    """
    today = today or datetime.now(timezone.utc).date()
    end = today - timedelta(days=1)
    # pd.DateOffset handles 29 Feb safely (date.replace(year=...) would crash).
    start = (pd.Timestamp(end) - pd.DateOffset(years=history_years)).date() + timedelta(days=1)
    return start, end


def fetch_all(cfg: Config, start: date, end: date) -> pd.DataFrame:
    """Fetch both sources. If one fails we keep the other, and the check will show the gap."""
    frames = []
    for name, fetcher in [(YF_SOURCE, fetch_yfinance), (ECB_SOURCE, fetch_ecb)]:
        print(f"Fetching {name} {start} to {end} ...")
        try:
            df = fetcher(cfg.pairs, start, end)
            print(f"  {len(df)} rows")
            frames.append(df)
        except Exception as exc:  # noqa: BLE001 - report and carry on with the other source
            print(f"  FAILED: {exc}")
    if not frames:
        return pd.DataFrame(columns=RATE_COLUMNS)
    return pd.concat(frames, ignore_index=True)


def write_sample(rates: pd.DataFrame, cfg: Config) -> None:
    """Save the last `sample_days` weekdays of both sources as a small CSV snapshot."""
    last_days = sorted(rates["date"].unique())[-cfg.sample_days :]
    sample = rates[rates["date"].isin(last_days)].sort_values(["date", "pair", "source"])
    cfg.sample_path.parent.mkdir(parents=True, exist_ok=True)
    sample.to_csv(cfg.sample_path, index=False, date_format="%Y-%m-%d", float_format="%.6f")
    print(f"Wrote {len(sample)} rows to {cfg.sample_path.relative_to(cfg.sample_path.parents[2])}")


def print_report(report: pd.DataFrame) -> None:
    """Plain table: one line per pair and source, plus any missing or extra dates."""
    print()
    print(f"{'pair':<8}{'source':<10}{'rows':>6}{'expected':>10}  result")
    for r in report.itertuples():
        note = ""
        if r.source == YF_SOURCE and r.passed and r.missing:
            note = f" ({len(r.missing)} market holidays skipped)"
        print(
            f"{r.pair:<8}{r.source:<10}{r.rows:>6}{r.expected:>10}  "
            f"{'PASS' if r.passed else 'FAIL'}{note}"
        )
        if not r.passed:
            if r.missing:
                print(f"{'':18}missing: {', '.join(str(d) for d in r.missing[:10])}")
            if r.extra:
                print(f"{'':18}extra:   {', '.join(str(d) for d in r.extra[:10])}")
    print()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--from-sample", action="store_true", help="load the committed CSV instead of fetching")
    args = parser.parse_args(argv)

    cfg = load_config()
    con = connect(cfg.db_path)

    if args.from_sample:
        rates = pd.read_csv(cfg.sample_path, parse_dates=["date"])
        start, end = rates["date"].min().date(), rates["date"].max().date()
        print(f"Loaded {len(rates)} rows from the CSV sample ({start} to {end})")
    else:
        start, end = default_window(cfg.history_years)
        rates = fetch_all(cfg, start, end)

    written = save_rates(con, rates)
    print(f"Saved {written} rows to {cfg.db_path.name}")

    stored = load_rates(con)
    report = check_row_counts(stored, cfg.pairs, start, end)
    print_report(report)

    if not args.from_sample and not rates.empty:
        write_sample(rates, cfg)

    all_passed = bool(report["passed"].all())
    print("Day 1 check:", "PASS - row counts match the trading days" if all_passed else "FAIL")
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
