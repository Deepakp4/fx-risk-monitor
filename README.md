# FX Risk & Data-Quality Monitor

[![tests](https://github.com/Deepakp4/fx-risk-monitor/actions/workflows/tests.yml/badge.svg)](https://github.com/Deepakp4/fx-risk-monitor/actions/workflows/tests.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![Licence: MIT](https://img.shields.io/badge/licence-MIT-green)

**The problem:** trading desks make risk decisions on market data they often never check.
**This tool** pulls daily FX rates from two free, independent sources, checks the data for gaps,
stale prices, spikes and disagreements between sources, and shows the results next to a
position-sizing risk simulator on one dashboard.

> Status: **Day 4 of 12 (MVP).** Data pipeline, data-quality checks, risk-of-ruin simulator,
> dashboard and CI are done. The risk engine and daily automation follow (see [PLAN.md](PLAN.md)).

![Dashboard](docs/dashboard.png)

## Quick start

See it in one command. This works on a fresh clone with no internet access for data, because
the dashboard falls back to the committed 60-day sample:

```bash
git clone https://github.com/Deepakp4/fx-risk-monitor.git
cd fx-risk-monitor
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app/dashboard.py
```

No API keys or accounts are needed: both data sources are free and public.

## Architecture

```mermaid
flowchart LR
    subgraph Sources["Free data sources"]
        YF["Yahoo Finance<br/>(yfinance)"]
        ECB["ECB euro<br/>reference rates"]
    end

    subgraph Pipeline["Pipeline: python -m src.load"]
        F["fetch.py<br/>download, retry,<br/>cross via EUR"]
        T["trading_days.py<br/>expected days,<br/>row-count check"]
    end

    DB[("DuckDB<br/>data/fx.duckdb<br/>rates + issues")]
    S["data/sample/<br/>60-day CSV"]

    subgraph Analysis["Analysis"]
        Q["quality.py<br/>4 data-quality checks"]
        R["ruin.py<br/>Monte Carlo risk of ruin"]
        REP["report.py<br/>plain-English summary"]
    end

    subgraph Outputs["Outputs"]
        D["app/dashboard.py<br/>Streamlit dashboard"]
        C["charts.py<br/>README charts (docs/)"]
        CLI["Command-line reports"]
    end

    YF --> F
    ECB --> F
    F --> T --> DB
    F -. refreshes .-> S
    DB --> Q
    S -. offline fallback .-> Q
    Q -- issues --> DB
    Q --> REP
    REP --> D
    Q --> D
    R --> D
    R --> C
    S --> C
    Q --> CLI
    R --> CLI
```

`config.toml` feeds every box: pairs, history length, file paths, quality thresholds and the
simulator's defaults all live there, not in the code.

### How the code is organised

Each module does one job and can be run and tested on its own.

| Layer | File | Job |
|---|---|---|
| Settings | `config.toml`, `src/config.py` | All tunable values, loaded into a typed object |
| Data fetching | `src/fetch.py` | The Yahoo and ECB fetchers, the cross-via-EUR maths, retries |
| Data fetching | `src/trading_days.py` | Expected trading days per source (TARGET calendar for ECB, weekdays for Yahoo) and the row-count check |
| Storage | `src/storage.py` | DuckDB tables `rates(date, pair, source, close)` and `issues`; upserts, so re-runs never duplicate |
| Orchestration | `src/load.py` | The one command that fetches, stores, checks row counts and refreshes the sample |
| Data quality | `src/quality.py` | The four checks (missing day, stale price, spike, source difference) |
| Risk metrics | `src/ruin.py` | Monte Carlo risk of ruin, drawdowns, and the gambler's-ruin formula it is checked against |
| Reporting | `src/report.py` | The plain-English summary line at the top of the dashboard |
| Reporting | `src/charts.py` | Generates the charts in this README |
| UI | `app/dashboard.py` | Streamlit dashboard: data health, prices and sources, risk of ruin |
| CI | `.github/workflows/tests.yml` | Runs the test suite on every push and pull request |

This is a monitoring tool, not a trading strategy, so there is deliberately no signal generator
or backtest engine. The "strategy" in the risk-of-ruin section is a made-up example used to show
how bet size drives risk.

## What it does

### 1. Fetch two independent sources

Two years of daily rates for **GBPUSD, EURUSD, USDJPY, AUDUSD, USDCAD, AUDNZD** from:

- **Yahoo Finance** (via `yfinance`): a market close per pair
- **ECB euro reference rates**: published against EUR at 14:15 CET. Other pairs are derived via
  EUR, for example `GBPUSD = USD per EUR / GBP per EUR`

Everything goes into one local **DuckDB** file, and the load checks that each source has a rate
for every trading day it should.

### 2. Check the data

| Check | Flags | Default threshold |
|---|---|---|
| Missing day | A trading day with no price | Calendar per source |
| Stale price | The same close repeated | 3+ trading days in a row |
| Spike | A daily move far above recent volatility | Over 5x the std. dev. of the previous 20 daily moves |
| Source difference | Yahoo and ECB disagree | Over 1% |

On two years of real data (2 Dec 2024 to 1 Dec 2026) it found 0 missing days, 0 stale prices,
18 spikes and 32 source differences. Most of the spikes cluster in early April 2025 (the US tariff
announcements): real market moves, which is exactly what a desk would want a human to confirm.

**Why the source tolerance is 1%, not 0.1%:** the ECB fixes at 14:15 CET while Yahoo's daily bar
closes later, so the two legitimately differ on volatile days. On the full two years the median
gap was 0.11 to 0.23% depending on the pair, and a 0.1% tolerance flagged 68% of rows. The chart
below shows every daily gap in the committed sample:

![Yahoo vs ECB daily gaps per pair against the 1% tolerance](docs/source_gap.png)

### 3. Measure position-sizing risk

A Monte Carlo simulator plays 10,000 random sequences of trades for a given win rate,
reward-to-risk and risk per trade, and counts how often the account falls to half its starting
value. It is checked against the textbook gambler's-ruin formula (within 2 percentage points in
every test case).

Same strategy (45% win rate, 1.5R payoff, +0.12R expected per trade), 500 trades, compounding:

| Risk per trade | Chance of losing half the account | Median final balance | Median worst drawdown |
|---|---|---|---|
| 2% | 0.5% | 2.99x | 29.4% |
| 5% | 18.3% | 7.71x | 59.1% |

Same edge, but the bigger bet size turns a near-zero risk into roughly a 1-in-5 chance of losing
half the account. **These are simulated numbers for a made-up strategy, not a track record.**

![Simulated balance paths at 2% and 5% risk per trade](docs/ruin_fan.png)

![Distribution of the worst drawdown per simulated run](docs/drawdown_hist.png)

## Run it

All commands run from the repo root.

```bash
python -m src.load                # live fetch of 2 years, store in DuckDB, check row counts
python -m src.load --from-sample  # offline: load the committed 60-day snapshot instead
python -m src.quality             # run the data-quality checks on what is stored
python -m src.ruin --win-rate 0.45 --reward-risk 1.5 --risk-pct 2   # risk of ruin
python -m src.charts              # regenerate the README charts in docs/ (offline)
streamlit run app/dashboard.py    # the dashboard (uses the database if loaded, else the sample)
pytest                            # the test suite (no internet needed)
```

To change pairs, history length or any threshold, edit `config.toml`.

### Example output

`python -m src.load` (live run, 2 Dec 2026):

```
pair    source      rows  expected  result
GBPUSD  yfinance     517       522  PASS (5 market holidays skipped)
...
GBPUSD  ecb          510       510  PASS
...
Day 1 check: PASS - row counts match the trading days
```

`python -m src.charts`:

```
2% risk: ruin 0.5%, median final 2.99x, median worst drawdown 29.4%
5% risk: ruin 18.3%, median final 7.71x, median worst drawdown 59.1%
AUDNZD: median |gap| 0.15%, max |gap| 1.22%, 60 days
...
Saved 3 charts to docs
```

## Tests

`pytest` runs the whole suite offline in about 10 seconds. Every data-quality check is tested by
planting a known problem (a gap, a repeated price, a spike, a source mismatch) in small fake data
and checking it is caught, and that clean data stays clean. The simulator is tested against the
exact gambler's-ruin formula. GitHub Actions runs the suite on every push and pull request.

## Limitations

- Daily closes only. Intraday spikes and timing differences inside a day are not visible.
- Yahoo Finance is an unofficial feed and can change without notice; the fetcher retries and the
  committed sample keeps the demo working if it is down.
- The risk-of-ruin model assumes independent trades with a fixed win rate and payoff. Real
  strategies have streaks, changing volatility and costs.

## Data and licence

Code: MIT. Market data comes from free public sources for personal, non-commercial use. Only a
small sample is committed; the full database stays local and is gitignored.
