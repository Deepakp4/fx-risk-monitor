"""DuckDB storage for daily FX rates.

One table, in "long" format: one row per (date, pair, source).
Long format makes it easy to compare sources later (Day 2 reconciliation).
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

# The columns every fetcher must return, in this order.
RATE_COLUMNS = ["date", "pair", "source", "close"]

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS rates (
    date   DATE    NOT NULL,
    pair   VARCHAR NOT NULL,   -- e.g. GBPUSD: price of 1 GBP in USD
    source VARCHAR NOT NULL,   -- 'yfinance' or 'ecb'
    close  DOUBLE  NOT NULL,   -- daily closing / reference rate
    PRIMARY KEY (date, pair, source)
)
"""


def connect(db_path: Path) -> duckdb.DuckDBPyConnection:
    """Open (or create) the DuckDB file and make sure the table exists."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    con.execute(CREATE_TABLE_SQL)
    return con


def save_rates(con: duckdb.DuckDBPyConnection, rates: pd.DataFrame) -> int:
    """Insert rates, replacing any existing row with the same (date, pair, source).

    Replacing (an "upsert") means re-running the pipeline never creates duplicates.
    Returns the number of rows written.
    """
    if rates.empty:
        return 0
    missing = set(RATE_COLUMNS) - set(rates.columns)
    if missing:
        raise ValueError(f"rates is missing columns: {sorted(missing)}")

    df = rates[RATE_COLUMNS].copy()
    df["date"] = pd.to_datetime(df["date"]).dt.date
    # Expose the DataFrame to SQL as a temporary view called "incoming".
    con.register("incoming", df)
    con.execute("INSERT OR REPLACE INTO rates SELECT date, pair, source, close FROM incoming")
    con.unregister("incoming")
    return len(df)


def load_rates(
    con: duckdb.DuckDBPyConnection,
    source: str | None = None,
    pair: str | None = None,
) -> pd.DataFrame:
    """Read rates back as a DataFrame, optionally filtered by source and/or pair."""
    query = "SELECT date, pair, source, close FROM rates WHERE 1=1"
    params: list[str] = []
    if source is not None:
        query += " AND source = ?"
        params.append(source)
    if pair is not None:
        query += " AND pair = ?"
        params.append(pair)
    query += " ORDER BY pair, source, date"
    df = con.execute(query, params).df()
    df["date"] = pd.to_datetime(df["date"])
    return df


def row_counts(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Rows per (pair, source), with first and last date. Used for the Day 1 check."""
    return con.execute(
        """
        SELECT pair, source, COUNT(*) AS rows, MIN(date) AS first_date, MAX(date) AS last_date
        FROM rates
        GROUP BY pair, source
        ORDER BY pair, source
        """
    ).df()
