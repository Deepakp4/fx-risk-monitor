"""Morning dashboard: data health, source comparison and risk of ruin on one screen.

Run from the repo root:   streamlit run app/dashboard.py

It reads the local DuckDB file if `python -m src.load` has been run. Otherwise
(e.g. a fresh clone) it falls back to the small CSV sample in data/sample/, so
the dashboard always opens. Set FX_DATA=sample to force the sample.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# `streamlit run app/dashboard.py` puts app/ on the path, not the repo root; add it.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import duckdb  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from src.config import load_config  # noqa: E402
from src.quality import run_all_checks  # noqa: E402
from src.report import CHECK_NAMES, summary_line  # noqa: E402
from src.ruin import simulate  # noqa: E402
from src.trading_days import check_row_counts  # noqa: E402

# Colours: one fixed colour per source and per check, so a colour always means the same thing.
SOURCE_COLOURS = {"yfinance": "#257de0", "ecb": "#f47230"}
CHECK_COLOURS = {
    "missing_day": "#257de0",
    "stale_price": "#f47230",
    "spike": "#00b894",
    "source_difference": "#f2a600",
}
FLAG_COLOUR = "#ec4647"
SOURCE_LABELS = {"yfinance": "Yahoo Finance", "ecb": "ECB reference rate"}

cfg = load_config()

st.set_page_config(page_title="FX Risk Monitor", page_icon="📈", layout="wide")


# ------------------------------------------------------------------ data


@st.cache_data(ttl=600)
def get_rates() -> tuple[pd.DataFrame, str]:
    """Rates from DuckDB if available, else the committed CSV sample."""
    use_sample = os.environ.get("FX_DATA") == "sample" or not cfg.db_path.exists()
    if not use_sample:
        try:
            con = duckdb.connect(str(cfg.db_path), read_only=True)
            rates = con.execute("SELECT date, pair, source, close FROM rates").df()
            con.close()
            if not rates.empty:
                rates["date"] = pd.to_datetime(rates["date"])
                return rates, "local database"
        except duckdb.Error:
            pass  # locked or missing table: fall back to the sample
    rates = pd.read_csv(cfg.sample_path, parse_dates=["date"])
    return rates, "CSV sample (60 days)"


@st.cache_data(ttl=600)
def get_checks(rates: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run the Day 1 row-count check and the Day 2 quality checks on the loaded window."""
    start, end = rates["date"].min().date(), rates["date"].max().date()
    issues = run_all_checks(rates, cfg.pairs, start, end, cfg.quality)
    counts = check_row_counts(rates, cfg.pairs, start, end)
    return issues, counts


@st.cache_data
def run_ruin(win_rate: float, rr: float, risk: float, trades: int, ruin: float, compounding: bool):  # type: ignore[no-untyped-def]
    return simulate(win_rate, rr, risk, trades, ruin_level=ruin, compounding=compounding, n_sims=10_000, seed=42)


def style(fig: go.Figure, height: int = 360) -> go.Figure:
    """Quiet chart styling: thin grid, legend on top, room for labels."""
    fig.update_layout(
        height=height,
        margin=dict(l=10, r=10, t=40, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        hovermode="x unified",
    )
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridwidth=0.5)
    return fig


rates, data_source = get_rates()
issues, counts = get_checks(rates)
latest = rates["date"].max()

# ---------------------------------------------------------------- header

st.title("FX Risk & Data-Quality Monitor")
st.caption(
    f"{len(cfg.pairs)} pairs · Yahoo Finance and ECB · {rates['date'].min():%d %b %Y} to "
    f"{latest:%d %b %Y} · source: {data_source}"
)
st.info(summary_line(rates, issues), icon="📋")

recent = issues[issues["date"] > latest - pd.Timedelta(days=30)]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Latest data", f"{latest:%a %d %b}")
c2.metric("Issues on latest day", int((issues["date"] == latest).sum()))
c3.metric("Issues, last 30 days", len(recent))
c4.metric("Row-count check", "PASS" if counts["passed"].all() else "FAIL")

tab_health, tab_prices, tab_ruin, tab_about = st.tabs(
    ["Data health", "Prices and sources", "Risk of ruin", "How it works"]
)

# ------------------------------------------------------------ data health

with tab_health:
    st.subheader("Issues found")
    f1, f2 = st.columns(2)
    pick_checks = f1.multiselect(
        "Check", list(CHECK_NAMES), default=list(CHECK_NAMES), format_func=lambda c: CHECK_NAMES[c]
    )
    pick_pairs = f2.multiselect("Pair", cfg.pairs, default=cfg.pairs)
    shown = issues[issues["check"].isin(pick_checks) & issues["pair"].isin(pick_pairs)]

    if shown.empty:
        st.success("No issues for this selection.")
    else:
        # Issues per month, stacked by check type.
        monthly = shown.assign(month=shown["date"].dt.to_period("M").dt.to_timestamp())
        monthly = monthly.groupby(["month", "check"]).size().unstack(fill_value=0)
        fig = go.Figure()
        for check in CHECK_NAMES:
            if check in monthly.columns:
                fig.add_bar(
                    x=monthly.index.strftime("%b %Y"), y=monthly[check], name=CHECK_NAMES[check].capitalize(),
                    marker_color=CHECK_COLOURS[check], marker_line_width=0,
                )
        fig.update_layout(barmode="stack", title="Issues per month", bargap=0.25)
        fig.update_xaxes(type="category")  # one bar per month that has issues
        fig.update_yaxes(title="issues")
        st.plotly_chart(style(fig, 300), width="stretch")

        table = shown.sort_values("date", ascending=False).assign(
            date=lambda d: d["date"].dt.date, check=lambda d: d["check"].map(CHECK_NAMES)
        )
        # Grow with the number of rows, up to a scrollable 320px.
        st.dataframe(table, hide_index=True, width="stretch", height=min(320, 38 + 35 * len(table)))

    st.subheader("Row counts against trading days")
    st.dataframe(
        counts.assign(
            source=counts["source"].map(SOURCE_LABELS),
            result=np.where(counts["passed"], "PASS", "FAIL"),
            skipped=counts["missing"].map(len),
        )[["pair", "source", "rows", "expected", "skipped", "result"]],
        hide_index=True,
        width="stretch",
        column_config={"skipped": st.column_config.NumberColumn("days missing", help="Yahoo may skip market holidays")},
    )

# ------------------------------------------------------- prices / sources

with tab_prices:
    pair = st.selectbox("Pair", cfg.pairs)
    one = rates[rates["pair"] == pair].pivot(index="date", columns="source", values="close").sort_index()
    pair_issues = issues[issues["pair"] == pair]

    fig = go.Figure()
    for source in ["yfinance", "ecb"]:
        if source in one.columns:
            fig.add_scatter(
                x=one.index, y=one[source], name=SOURCE_LABELS[source], mode="lines",
                line=dict(color=SOURCE_COLOURS[source], width=2),
            )
    if not pair_issues.empty and "yfinance" in one.columns:
        flagged = one.reindex(pair_issues["date"].unique())
        price = flagged["yfinance"].fillna(flagged.get("ecb"))
        fig.add_scatter(
            x=flagged.index, y=price, name="Flagged issue", mode="markers",
            marker=dict(color=FLAG_COLOUR, size=9, symbol="x"),
        )
    fig.update_layout(title=f"{pair} daily close")
    st.plotly_chart(style(fig, 380), width="stretch")

    if {"yfinance", "ecb"} <= set(one.columns):
        diff = ((one["yfinance"] / one["ecb"] - 1) * 100).dropna()
        tol = cfg.quality.source_diff_pct
        fig = go.Figure()
        fig.add_scatter(x=diff.index, y=diff, name="Yahoo vs ECB", mode="lines", line=dict(color="#6a4ce2", width=2))
        for level in (tol, -tol):
            fig.add_hline(y=level, line_dash="dash", line_color=FLAG_COLOUR, line_width=1)
        fig.add_annotation(
            x=diff.index[-1], y=tol, text=f"±{tol:g}% tolerance", showarrow=False, yshift=10, xanchor="right"
        )
        fig.update_layout(title="Difference between the sources (%)", showlegend=False)
        fig.update_yaxes(title="Yahoo / ECB − 1, %", ticksuffix="%")
        st.plotly_chart(style(fig, 280), width="stretch")
        st.caption(
            f"Median gap {diff.abs().median():.2f}%. The ECB fixes at 14:15 CET while Yahoo's close "
            "comes later, so some gap is normal; above the dashed lines it is flagged."
        )

# ------------------------------------------------------------ risk of ruin

with tab_ruin:
    st.subheader("How often does a strategy blow up the account?")
    # Disclaimer wording from deepak's Codespace version of the dashboard (PR #5).
    st.caption(
        "Simulation only: 10,000 runs of a hypothetical strategy. "
        "Not a trading recommendation or real performance."
    )
    left, right = st.columns([1, 2])
    with left:
        win_rate = st.slider("Win rate", 0.20, 0.80, 0.45, 0.01, format="%.2f")
        rr = st.slider("Reward to risk (a win pays this many R)", 0.5, 5.0, 1.5, 0.1)
        risk = st.slider("Risk per trade (% of account)", 0.25, 10.0, 2.0, 0.25)
        trades = st.slider("Number of trades", 50, 1000, 500, 50)
        ruin_pct = st.slider("Ruin = account falls to (% of start)", 10, 90, 50, 5)
        compounding = st.toggle("Compounding (risk % of current balance)", value=True)
    res = run_ruin(win_rate, rr, risk, trades, ruin_pct / 100, compounding)
    edge = win_rate * rr - (1 - win_rate)
    with right:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Chance of ruin", f"{res.prob_ruin:.1%}", help=f"± {res.std_error:.1%} simulation noise")
        m2.metric("Median final balance", f"{res.median_final:.2f}x")
        m3.metric("Median worst drawdown", f"{res.median_max_drawdown:.0%}")
        m4.metric("Expected value per trade", f"{edge:+.2f}R")

        low, mid, high = res.percentile_paths
        x = np.arange(len(mid))
        fig = go.Figure()
        fig.add_scatter(x=x, y=high, mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip")
        fig.add_scatter(
            x=x, y=low, mode="lines", line=dict(width=0), fill="tonexty",
            fillcolor="rgba(37,125,224,0.18)", name="5th to 95th percentile",
        )
        fig.add_scatter(x=x, y=mid, mode="lines", line=dict(color="#257de0", width=2), name="Median run")
        fig.add_hline(y=ruin_pct / 100, line_dash="dash", line_color=FLAG_COLOUR, line_width=1)
        fig.add_annotation(x=0, y=np.log10(ruin_pct / 100), text="ruin level", showarrow=False, yshift=-10, xanchor="left")
        fig.update_layout(title="Account balance (1.0 = starting balance)")
        fig.update_xaxes(title="trade number")
        # Log scale so doubling looks the same size everywhere; label the ticks as multiples.
        ticks = [0.1, 0.25, 0.5, 1, 2, 4, 8, 16, 32, 64, 128]
        fig.update_yaxes(
            type="log", title="balance, log scale", tickvals=ticks, ticktext=[f"{t:g}x" for t in ticks]
        )
        st.plotly_chart(style(fig, 380), width="stretch")
        st.caption(
            f"5th to 95th percentile final balance: {res.p5_final:.2f}x to {res.p95_final:.2f}x. "
            "Try the same strategy at 2% and at 5% risk per trade."
        )

# -------------------------------------------------------------- about

with tab_about:
    q = cfg.quality
    st.markdown(
        f"""
**Data.** Daily rates for {", ".join(cfg.pairs)} from two free, independent sources: Yahoo Finance
(a market close per pair) and the ECB's euro reference rates (published against EUR at 14:15 CET;
other pairs are derived via EUR, e.g. GBPUSD = USD per EUR ÷ GBP per EUR). Stored in DuckDB.

**Checks** (thresholds live in `config.toml`):

| Check | Flags |
|---|---|
| Missing day | a trading day with no price (ECB: TARGET calendar; Yahoo: every weekday, holidays allowed) |
| Stale price | the same close on {q.stale_min_days}+ trading days in a row |
| Spike | a daily move above {q.spike_sigma:g}x the volatility of the previous {q.spike_window} moves |
| Source difference | Yahoo and ECB more than {q.source_diff_pct:g}% apart |

A flag means "a human should look", not "the data is wrong": most spikes on real data are real
market moves (e.g. the April 2025 tariff announcements).

**Risk of ruin.** Monte Carlo of 10,000 trade sequences, checked against the textbook gambler's-ruin
formula in the tests.
"""
    )
