"""README charts: three PNGs made from the tool's own output, saved into docs/.

1. ruin_fan.png       - balance after each trade (median and 5th-95th percentile band)
                        for the same strategy at two bet sizes
2. drawdown_hist.png  - how deep the worst peak-to-trough fall gets, across all runs,
                        at the same two bet sizes
3. source_gap.png     - every Yahoo-vs-ECB gap in the committed 60-day sample, per pair,
                        against the 1% source-difference tolerance

Everything runs offline: the ruin charts are simulated (fixed seed, so they repeat
exactly) and the gap chart reads data/sample/, not the live database.

Run with:  python -m src.charts
"""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path

import matplotlib

# "Agg" draws straight to image files, so this works on a server with no screen (and in CI).
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  (must come after choosing the backend)
from matplotlib.ticker import FuncFormatter  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from src.config import REPO_ROOT, load_config  # noqa: E402
from src.quality import source_gap_pct  # noqa: E402
from src.ruin import RuinResult, simulate  # noqa: E402

# Colours: a validated colour-blind-safe pair (blue, orange), plus greys for text and grid.
BLUE = "#257de0"
ORANGE = "#f47230"
TEXT = "#191919"
MUTED = "#666666"
GRID = "#e6e6e6"


def load_chart_settings(path: Path = REPO_ROOT / "config.toml") -> tuple[dict, dict]:
    """Return the [ruin] and [charts] sections of config.toml."""
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    return raw["ruin"], raw["charts"]


def gaps_by_pair(rates: pd.DataFrame) -> dict[str, np.ndarray]:
    """Yahoo-vs-ECB gaps (percent) grouped by pair, pairs in alphabetical order.

    Uses the same formula as the source-difference quality check.
    """
    gaps = source_gap_pct(rates)
    out: dict[str, np.ndarray] = {}
    for pair in sorted(gaps.index.get_level_values("pair").unique()):
        out[pair] = gaps.xs(pair, level="pair").to_numpy()
    return out


def run_ruin_cases(ruin: dict, risk_pcts: list[float]) -> dict[float, RuinResult]:
    """Simulate the [ruin] strategy once per bet size. Same seed, so only the bet size differs."""
    results: dict[float, RuinResult] = {}
    for risk in risk_pcts:
        results[risk] = simulate(
            ruin["win_rate"],
            ruin["reward_risk"],
            risk,
            ruin["n_trades"],
            ruin_level=ruin["ruin_pct"] / 100,
            compounding=ruin["compounding"],
            n_sims=ruin["n_sims"],
            seed=ruin["seed"],
        )
    return results


def _style(ax: plt.Axes) -> None:
    """Quiet axes: light horizontal grid, no top/right frame, grey tick labels."""
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
    for side in ["left", "bottom"]:
        ax.spines[side].set_color(MUTED)
    ax.tick_params(colors=MUTED, labelsize=9)


def plot_ruin_fan(results: dict[float, RuinResult], ruin: dict, out: Path) -> None:
    """One panel per bet size, same log scale, so the wider spread at 5% is obvious."""
    fig, axes = plt.subplots(1, len(results), figsize=(10, 4), sharey=True)
    colours = [BLUE, ORANGE]
    for ax, (risk, res), colour in zip(axes, results.items(), colours):
        low, mid, high = res.percentile_paths
        trades = np.arange(len(mid))
        ax.fill_between(trades, low, high, color=colour, alpha=0.18, linewidth=0,
                        label="5th to 95th percentile")
        ax.plot(trades, mid, color=colour, linewidth=1.5, label="Median run")
        ax.axhline(ruin["ruin_pct"] / 100, color=MUTED, linestyle="--", linewidth=1)
        ax.text(2, ruin["ruin_pct"] / 100 * 1.06, f"Ruin line ({ruin['ruin_pct']:g}% of start)",
                color=MUTED, fontsize=8)
        ax.set_yscale("log")
        # Plain tick labels (0.5x, 1x, 10x) instead of matplotlib's default 10^0 style.
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}x"))
        ax.set_title(f"{risk:g}% risked per trade: {res.prob_ruin:.1%} of runs hit ruin",
                     color=TEXT, fontsize=10, loc="left")
        ax.set_xlabel("Trade number", color=MUTED, fontsize=9)
        _style(ax)
    axes[0].set_ylabel("Balance (1 = starting balance, log scale)", color=MUTED, fontsize=9)
    axes[0].legend(frameon=False, fontsize=8, loc="upper left")
    fig.suptitle(
        f"Simulated balances: {ruin['win_rate']:.0%} win rate, {ruin['reward_risk']:g}R payoff, "
        f"{ruin['n_sims']:,} runs (made-up strategy, not a track record)",
        color=TEXT, fontsize=11, x=0.01, ha="left",
    )
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)


def plot_drawdown_hist(results: dict[float, RuinResult], out: Path) -> None:
    """Overlaid histograms of each run's worst drawdown, as % of the peak balance."""
    fig, ax = plt.subplots(figsize=(10, 4))
    bins = np.linspace(0, 100, 51)  # 2-percentage-point buckets
    for (risk, res), colour in zip(results.items(), [BLUE, ORANGE]):
        drawdowns = res.max_drawdowns * 100
        share = np.ones_like(drawdowns) / len(drawdowns) * 100  # each run counts as 100/n %
        ax.hist(drawdowns, bins=bins, weights=share, color=colour, alpha=0.55,
                edgecolor="white", linewidth=0.5,
                label=f"{risk:g}% risk per trade (median {np.median(drawdowns):.0f}%)")
    ax.set_xlabel("Worst peak-to-trough fall in the run (% of peak balance)", color=MUTED, fontsize=9)
    ax.set_ylabel("Share of runs (%)", color=MUTED, fontsize=9)
    ax.set_title("Worst drawdown per simulated run: same strategy, two bet sizes",
                 color=TEXT, fontsize=11, loc="left")
    ax.legend(frameon=False, fontsize=9)
    _style(ax)
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)


def plot_source_gaps(gaps: dict[str, np.ndarray], tolerance_pct: float, start: str, end: str,
                     out: Path) -> None:
    """A dot per day per pair, with the tolerance band, to show why the threshold is 1%."""
    fig, ax = plt.subplots(figsize=(10, 4))
    rng = np.random.default_rng(0)  # small sideways jitter so dots don't sit on top of each other
    for i, (pair, values) in enumerate(gaps.items()):
        x = i + rng.uniform(-0.18, 0.18, size=len(values))
        ax.scatter(x, values, s=14, color=BLUE, alpha=0.6, linewidths=0)
    for level in [tolerance_pct, -tolerance_pct]:
        ax.axhline(level, color=MUTED, linestyle="--", linewidth=1)
    ax.axhline(0, color=GRID, linewidth=1)
    ax.text(len(gaps) - 0.5, tolerance_pct, f" ±{tolerance_pct:g}% tolerance",
            color=MUTED, fontsize=8, va="bottom", ha="right")
    ax.set_xticks(range(len(gaps)))
    ax.set_xticklabels(list(gaps.keys()))
    ax.set_ylabel("Yahoo vs ECB (%)", color=MUTED, fontsize=9)
    total = sum(len(v) for v in gaps.values())
    outside = sum(int((np.abs(v) > tolerance_pct).sum()) for v in gaps.values())
    ax.set_title(
        f"Yahoo vs ECB, {start} to {end} (committed sample): "
        f"{outside} of {total} daily gaps outside ±{tolerance_pct:g}%",
        color=TEXT, fontsize=11, loc="left",
    )
    _style(ax)
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)


def main() -> int:
    cfg = load_config()
    ruin, charts = load_chart_settings()
    out_dir = REPO_ROOT / charts["out_dir"]
    out_dir.mkdir(parents=True, exist_ok=True)

    results = run_ruin_cases(ruin, [float(r) for r in charts["risk_pcts"]])
    plot_ruin_fan(results, ruin, out_dir / "ruin_fan.png")
    plot_drawdown_hist(results, out_dir / "drawdown_hist.png")
    for risk, res in results.items():
        print(f"{risk:g}% risk: ruin {res.prob_ruin:.1%}, median final {res.median_final:.2f}x, "
              f"median worst drawdown {res.median_max_drawdown:.1%}")

    rates = pd.read_csv(cfg.sample_path, parse_dates=["date"])
    gaps = gaps_by_pair(rates)
    start, end = rates["date"].min().date(), rates["date"].max().date()
    plot_source_gaps(gaps, cfg.quality.source_diff_pct, str(start), str(end),
                     out_dir / "source_gap.png")
    for pair, values in gaps.items():
        print(f"{pair}: median |gap| {np.median(np.abs(values)):.2f}%, "
              f"max |gap| {np.max(np.abs(values)):.2f}%, {len(values)} days")

    print(f"Saved 3 charts to {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
