# FX Risk & Data-Quality Monitor

**The problem:** trading desks make risk decisions on market data they often never check.
**This tool** pulls daily FX rates from two free, independent sources every morning, checks the
data for gaps and mismatches, and (as the build progresses) measures portfolio risk on one screen.

> Status: **Day 4 of 12 (MVP).** Data pipeline, data-quality checks, risk-of-ruin simulator,
> dashboard and CI are done. The risk engine and daily automation follow (see [PLAN.md](PLAN.md)).

![Dashboard](docs/dashboard.png)

**See it in one command** (works on a fresh clone, using the committed data sample):

```bash
pip install -r requirements.txt && streamlit run app/dashboard.py
```

## What it does today

- Fetches 2 years of daily rates for **GBPUSD, EURUSD, USDJPY, AUDUSD, USDCAD, AUDNZD** from
  - **Yahoo Finance** (via `yfinance`): a market close per pair
  - **ECB euro reference rates**: published against EUR at 14:15 CET; other pairs derived via EUR
    (`GBPUSD = USD per EUR / GBP per EUR`)
- Stores everything in a single **DuckDB** file (`data/fx.duckdb`)
- Checks that every source has a rate for every trading day it should, and lists any gaps
- Runs four **data-quality checks** and stores the issues in DuckDB:

| Check | Flags | Default threshold |
|---|---|---|
| Missing day | A trading day with no price | Calendar per source |
| Stale price | The same close repeated | 3+ trading days in a row |
| Spike | A daily move far above recent volatility | Over 5x the std. dev. of the previous 20 daily moves |
| Source difference | Yahoo and ECB disagree | Over 1% |

On two years of real data (2 Dec 2024 to 1 Dec 2026) it found 0 missing days, 0 stale prices,
18 spikes and 32 source differences. Most of the spikes cluster in early April 2025 (the US tariff
announcements): real market moves, which is exactly what a desk would want a human to confirm.

### Risk of ruin

A Monte Carlo simulator: 10,000 random sequences of trades for a given win rate, reward-to-risk
and risk per trade, counting how often the account falls to half its starting value. It is
checked against the textbook gambler's-ruin formula (within 2 percentage points in every test case).

Same strategy (45% win rate, 1.5R payoff, +0.12R expected per trade), 500 trades, compounding:

| Risk per trade | Chance of losing half the account | Median final balance |
|---|---|---|
| 2% | 0.5% | 2.99x |
| 5% | 18.3% | 7.71x |

Same edge, but the bigger bet size turns a near-zero risk into roughly a 1-in-5 chance of losing
half the account. These are simulated numbers for a made-up strategy, not a track record.

## Run it

```bash
pip install -r requirements.txt
python -m src.load                # live fetch, store, check
python -m src.load --from-sample  # offline, using the committed 60-day snapshot
python -m src.quality             # run the data-quality checks on what's stored
python -m src.ruin --win-rate 0.45 --reward-risk 1.5 --risk-pct 2   # risk of ruin
streamlit run app/dashboard.py    # the dashboard (uses the database if loaded, else the sample)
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

## Explore the data yourself

`notebooks/01_meet_the_data.ipynb` walks through the raw data step by step, with exercises.
See [notebooks/README.md](notebooks/README.md) to set it up.

## How it works

| File | Job |
|---|---|
| `config.toml` | Pairs, history length, file paths |
| `src/config.py` | Loads the config into a typed object |
| `src/fetch.py` | The two fetchers, the cross-via-EUR maths, retries |
| `src/storage.py` | DuckDB table `rates(date, pair, source, close)`, upsert so re-runs never duplicate |
| `src/trading_days.py` | Expected days per source (TARGET calendar for ECB, weekdays for Yahoo) and the row-count check |
| `src/load.py` | The one command that fetches, stores and checks row counts |
| `src/quality.py` | The four data-quality checks |
| `src/ruin.py` | Monte Carlo risk of ruin and the gambler's-ruin formula |
| `src/report.py` | The plain-English summary line |
| `app/dashboard.py` | Streamlit dashboard: data health, prices and sources, risk of ruin |
| `.github/workflows/tests.yml` | Runs the tests on every push and pull request |
| `data/sample/` | Small CSV snapshot so the demo works if a source is down |

**Known differences between the sources:** the ECB fixes at 14:15 CET, while Yahoo's daily bar
closes later, so the two can legitimately differ on volatile days. On real data the median gap is
0.11 to 0.23% depending on the pair; a 0.1% tolerance flagged 68% of rows, so the default is 1%
(set in `config.toml`).

## Data and licence

Code: MIT. Market data comes from free public sources for personal, non-commercial use. Only a
small sample is committed; the full database stays local.
