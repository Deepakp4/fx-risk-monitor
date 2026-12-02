# FX Risk & Data-Quality Monitor

**The problem:** trading desks make risk decisions on market data they often never check.
**This tool** pulls daily FX rates from two free, independent sources every morning, checks the
data for gaps and mismatches, and (as the build progresses) measures portfolio risk on one screen.

> Status: **Day 1 of 12.** The data pipeline is done. Quality checks, risk-of-ruin and the
> dashboard follow (see [PLAN.md](PLAN.md)).

## What it does today

- Fetches 2 years of daily rates for **GBPUSD, EURUSD, USDJPY, AUDUSD, USDCAD, AUDNZD** from
  - **Yahoo Finance** (via `yfinance`): a market close per pair
  - **ECB euro reference rates**: published against EUR at 14:15 CET; other pairs derived via EUR
    (`GBPUSD = USD per EUR / GBP per EUR`)
- Stores everything in a single **DuckDB** file (`data/fx.duckdb`)
- Checks that every source has a rate for every trading day it should, and lists any gaps

## Run it

```bash
pip install -r requirements.txt
python -m src.load                # live fetch, store, check
python -m src.load --from-sample  # offline, using the committed 60-day snapshot
pytest                            # tests (no internet needed)
```

Example output (live run, 2 Dec 2026):

```
pair    source      rows  expected  result
GBPUSD  yfinance     517       522  PASS (5 market holidays skipped)
...
GBPUSD  ecb          510       510  PASS
...
Day 1 check: PASS - row counts match the trading days
```

## How it works

| File | Job |
|---|---|
| `config.toml` | Pairs, history length, file paths |
| `src/config.py` | Loads the config into a typed object |
| `src/fetch.py` | The two fetchers, the cross-via-EUR maths, retries |
| `src/storage.py` | DuckDB table `rates(date, pair, source, close)`, upsert so re-runs never duplicate |
| `src/trading_days.py` | Expected days per source (TARGET calendar for ECB, weekdays for Yahoo) and the row-count check |
| `src/load.py` | The one command that runs it all |
| `data/sample/` | Small CSV snapshot so the demo works if a source is down |

**Known differences between the sources:** the ECB fixes at 14:15 CET, while Yahoo's daily bar
closes late in the London evening, so the two can legitimately differ on volatile days. The Day 2
reconciliation check has to allow for this.

## Data and licence

Code: MIT. Market data comes from free public sources for personal, non-commercial use. Only a
small sample is committed; the full database stays local.
