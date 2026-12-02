# House rules for Claude Code

Read `PLAN.md` first. Sessions start with "Read PLAN.md and build Day N."

## Code
- Python 3.11+, pandas and NumPy. Type hints on every function.
- Plain-English comments and docstrings: explain *why*, so every line can be explained in an interview.
- Keep modules small and boring. No clever one-liners where a loop reads better.
- Free data only. No paid APIs, no API keys.
- Settings live in `config.toml`, not hard-coded in modules.

## Tests
- Every data-quality check and every calculation gets a pytest test.
- Tests never touch the network: use small fake DataFrames or saved fixtures.
- Run `pytest` before every commit.

## Git
- One day = one branch = one pull request.
- Small commits with clear messages, one idea each.

## Data
- The DuckDB file (`data/fx.duckdb`) is local only and gitignored.
- Only a small CSV sample goes in `data/sample/` (licence: personal, non-commercial use).

## Honesty
- Only report numbers the tool actually produced. No invented backtests, Sharpe ratios or profits.
- Mark guesses and assumptions clearly in code comments and PR descriptions.
