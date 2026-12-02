# FX Risk & Data-Quality Monitor: Build Plan

Copied from the planning document (1 Dec 2026) so Claude Code always has it.
Start each session with: "Read PLAN.md and build Day N."

## Goal and pitch

Build a small, live tool that a trade support or trading risk team would recognise on sight:
it checks FX market data every morning, flags bad data, measures portfolio risk, and shows it
all on one screen. A working MVP is due in 4 days; the full version follows in about 12 days.

**Who it is for:** trade support, trade operations, trading risk, market risk and junior risk
analyst roles at UK firms with a sponsor licence (banks, brokers, exchanges, fintechs).

**One-line story:** "I trade my own FX account, so I built the data-quality and risk tooling I
wished I had, and it runs automatically every morning."

**What it proves:**

- I don't trust data blindly: it catches gaps, stale prices, spikes and mismatches between two sources.
- I think in risk, not predictions: exposure, VaR, drawdown, limit breaches and risk of ruin.
- I build things that run without babysitting: scheduled jobs, tests and CI.
- I explain it simply: a morning summary in plain English.

## Scope

| Part | What it does | MVP (day 4) | Full (day 12) |
|---|---|---|---|
| Market data pipeline | Pulls daily FX rates for 6 pairs (GBPUSD, EURUSD, USDJPY, AUDUSD, USDCAD, AUDNZD) from two free sources and stores them | Yes | Adds intraday (hourly) data |
| Data-quality checks | Flags missing days, stale prices, spikes (outliers vs recent volatility) and differences between the two sources above a tolerance | Yes | Adds a reconciliation report per day |
| Risk-of-ruin simulator | Monte Carlo of a strategy's win rate, payoff and risk per trade: how often the account blows up | Yes | Adds a compounding-challenge comparison |
| Risk engine | Exposure by currency, 1-day historical VaR (95%), max drawdown and position-limit breaches for a sample portfolio | No | Yes |
| Morning dashboard | Streamlit page: today's data issues, risk numbers and a plain-English summary | Basic | Polished, deployed with a live link |
| Automation and tests | pytest tests, GitHub Actions CI, a scheduled daily run | Tests + CI | Adds the scheduled run and alerts |

**Out of scope:** price prediction, trading signals, live order placement, paid data feeds, and
anything that uses real account balances.

## Architecture and tech stack

Data flow: 2 sources → DuckDB → 3 analysis parts → 1 dashboard. GitHub Actions runs the
pipeline each weekday morning.

| Layer | Choice | Why |
|---|---|---|
| Language | Python 3.11, pandas, NumPy | Matches the CV and most desk job ads |
| Data | yfinance (daily FX), ECB euro reference rates (crosses derived via EUR) | Free; two independent sources make reconciliation possible |
| Storage | DuckDB file | SQL on a single file, no server to run |
| Dashboard | Streamlit, deployed on Streamlit Community Cloud | Free live link for recruiters |
| Tests and CI | pytest, GitHub Actions | Shows engineering discipline |
| Scheduling | GitHub Actions cron (weekdays 07:00) | Runs without a laptop being on |

**Repo structure:** `src/` (fetch.py, quality.py, risk.py, ruin.py, report.py), `app/dashboard.py`,
`tests/`, `data/sample/`, `.github/workflows/`, `PLAN.md`, `CLAUDE.md`, `README.md`.

## Build plan

Each day ends with a check that must pass before moving on. One day = one branch = one PR.

1. **Day 1: Repo and data pipeline.** Set up the repo, config and DuckDB storage; fetch 2 years
   of daily rates for the 6 pairs from both sources.
   *Check: one command loads both sources and the row counts match the trading days.*
2. **Day 2: Data-quality checks.** Missing days, stale prices (unchanged for 3+ days), spikes
   (move above 5x recent volatility) and source differences above 0.1%.
   *Check: tests plant one of each problem in fake data and every one is caught.*
3. **Day 3: Risk of ruin.** Monte Carlo of 10,000 runs for a given win rate, reward-to-risk and
   risk per trade. *Check: results match the textbook formula for a simple case within 2%.*
4. **Day 4: Basic dashboard, CI, README.** Streamlit page with today's issues and the ruin
   simulator; GitHub Actions runs the tests.
   *Check: a stranger can clone, run one command and see the dashboard.*
5. **Days 5–7: Risk engine.** Sample portfolio, exposure by currency, 1-day historical VaR (95%),
   max drawdown, limit breaches. *Check: VaR and drawdown verified by hand in a spreadsheet for one day.*
6. **Days 8–9: Automation.** Scheduled GitHub Actions run every weekday at 07:00, saving a daily
   report; a plain-English summary line. *Check: three days of reports appear without touching anything.*
7. **Days 10–11: Polish and deploy.** Deploy on Streamlit Community Cloud, add screenshots,
   record a 60-second demo. *Check: the live link works on a phone.*
8. **Day 12: Sell it.** Update the CV, LinkedIn and outreach messages.

## Risks and rules

| Risk | Fallback |
|---|---|
| Building eats the days meant for applying | Hard stop at day 4 for the MVP |
| A free data source changes or blocks requests | Keep a saved CSV snapshot in the repo so the demo always works |
| Code I can't explain | One branch a day, read every change, end-of-day quiz |
| Overclaiming in the README or CV | Only numbers the tool actually produced; no invented backtests, Sharpe ratios or profits |
| Data licence terms | Personal, non-commercial use only; no redistribution of raw data beyond small samples |

**Honesty rules:** describe the trading as a personal account, not a track record; present the
project as risk and data tooling, never as a money-making strategy.
