"""Basic dashboard for stored FX data-quality issues and risk of ruin."""

from __future__ import annotations

import tomllib
from typing import Any

import streamlit as st

from src.config import REPO_ROOT, load_config
from src.ruin import simulate
from src.storage import connect, load_issues, load_rates


def _ruin_defaults() -> dict[str, Any]:
    """Read simulator defaults from config so settings stay outside the code."""
    with open(REPO_ROOT / "config.toml", "rb") as config_file:
        return tomllib.load(config_file)["ruin"]


def _show_data_quality() -> None:
    """Show the latest stored rates and data-quality report, if available."""
    cfg = load_config()
    st.header("Market data quality")

    if not cfg.db_path.exists():
        st.info("No local market data found. Run `python -m src.load --from-sample` to load the sample.")
        return

    con = connect(cfg.db_path)
    try:
        rates = load_rates(con)
        issues = load_issues(con)
    finally:
        con.close()

    if rates.empty:
        st.info("No rates are stored yet. Run `python -m src.load --from-sample` to load the sample.")
        return

    latest_date = rates["date"].max().date()
    first_date = rates["date"].min().date()
    metric_col, range_col = st.columns(2)
    metric_col.metric("Stored rate rows", f"{len(rates):,}")
    range_col.metric("Latest rate date", latest_date.isoformat())
    st.caption(f"Available rate history: {first_date.isoformat()} to {latest_date.isoformat()}.")

    if issues.empty:
        st.info("No saved quality report found. Run `python -m src.quality` to check the stored rates.")
        return

    latest_issue_date = issues["date"].max().date()
    latest_issues = issues[issues["date"].dt.date == latest_issue_date]
    st.subheader(f"Most recent issue date: {latest_issue_date.isoformat()}")
    st.dataframe(latest_issues, hide_index=True, use_container_width=True)
    st.caption(
        f"{len(issues):,} issues in the last saved quality report. "
        "Run `python -m src.quality` after updating rates to refresh it."
    )


def _show_ruin_simulator() -> None:
    """Collect strategy assumptions and display their Monte Carlo outcomes."""
    defaults = _ruin_defaults()
    st.header("Risk of ruin")
    st.caption(
        "Simulation only: these inputs describe a hypothetical strategy, "
        "not a trading recommendation or real performance."
    )

    with st.form("ruin_simulator"):
        win_rate = st.number_input(
            "Win rate",
            min_value=0.01,
            max_value=0.99,
            value=float(defaults["win_rate"]),
            step=0.01,
            format="%.2f",
        )
        reward_risk = st.number_input(
            "Reward-to-risk ratio",
            min_value=0.1,
            max_value=10.0,
            value=float(defaults["reward_risk"]),
            step=0.1,
        )
        risk_pct = st.number_input(
            "Risk per trade (%)",
            min_value=0.1,
            max_value=99.0,
            value=float(defaults["risk_pct"]),
            step=0.1,
        )
        n_trades = st.number_input(
            "Trades per simulation",
            min_value=1,
            max_value=5000,
            value=int(defaults["n_trades"]),
            step=1,
        )
        ruin_pct = st.number_input(
            "Ruin threshold (% of starting balance)",
            min_value=1.0,
            max_value=99.0,
            value=float(defaults["ruin_pct"]),
            step=1.0,
        )
        compounding = st.checkbox(
            "Compound position size",
            value=bool(defaults["compounding"]),
        )
        submitted = st.form_submit_button("Run simulation")

    if not submitted:
        st.info("Adjust the assumptions and run the simulation to see its results.")
        return

    result = simulate(
        win_rate=win_rate,
        reward_risk=reward_risk,
        risk_pct=risk_pct,
        n_trades=n_trades,
        ruin_level=ruin_pct / 100,
        compounding=compounding,
        n_sims=int(defaults["n_sims"]),
        seed=int(defaults["seed"]),
    )
    edge = win_rate * reward_risk - (1 - win_rate)
    st.caption(f"Expected value per trade: {edge:+.2f}R")

    ruin_col, error_col, final_col, drawdown_col = st.columns(4)
    ruin_col.metric("Chance of reaching ruin threshold", f"{result.prob_ruin:.1%}")
    error_col.metric("Monte Carlo standard error", f"±{result.std_error:.1%}")
    final_col.metric("Median final balance", f"{result.median_final:.2f}× start")
    drawdown_col.metric("Median max drawdown", f"{result.median_max_drawdown:.1%}")
    st.caption(
        f"5th-95th percentile final balance: {result.p5_final:.2f}x to "
        f"{result.p95_final:.2f}x start, across {result.n_sims:,} simulated runs."
    )


def main() -> None:
    """Render the dashboard."""
    st.set_page_config(page_title="FX Risk Monitor", layout="wide")
    st.title("FX Risk & Data-Quality Monitor")
    _show_data_quality()
    st.divider()
    _show_ruin_simulator()


if __name__ == "__main__":
    main()
