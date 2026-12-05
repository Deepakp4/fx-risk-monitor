"""Day 3: risk of ruin.

How often does a trading strategy blow up the account? We answer it two ways:

1. Monte Carlo: simulate 10,000 random sequences of trades and count how many
   runs fall to the "ruin" level (by default 50% of the starting balance).
2. Textbook formula (gambler's ruin): an exact answer for the simple case
   (fixed bet size, 1:1 payoff), used to prove the simulation is right.

Each trade either wins `reward_risk` x the amount risked, or loses the amount risked.

Run with:  python -m src.ruin --win-rate 0.45 --reward-risk 2 --risk-pct 2
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field

import numpy as np

from src.config import REPO_ROOT

# A tiny allowance for floating-point error, so 1 - 10 x 0.1 counts as exactly 0.
EPS = 1e-9


@dataclass(frozen=True)
class RuinResult:
    """Summary of one Monte Carlo experiment. Balances are relative to a start of 1.0."""

    prob_ruin: float            # share of runs that hit the ruin level
    std_error: float            # Monte Carlo noise on prob_ruin (1 standard error)
    median_final: float         # median balance at the end (1.0 = break-even)
    p5_final: float             # 5th percentile final balance (a bad outcome)
    p95_final: float            # 95th percentile final balance (a good outcome)
    median_max_drawdown: float  # median worst peak-to-trough fall, as a fraction
    n_sims: int
    # Balance after each trade at the 5th, 50th and 95th percentile across all runs
    # (shape 3 x n_trades+1). Used for the dashboard's fan chart; left out of == checks.
    percentile_paths: np.ndarray = field(default=None, compare=False, repr=False)  # type: ignore[assignment]
    # Worst peak-to-trough fall of every simulated run (length n_sims), for the
    # drawdown histogram in the README. Left out of == checks for the same reason.
    max_drawdowns: np.ndarray = field(default=None, compare=False, repr=False)  # type: ignore[assignment]


def simulate(
    win_rate: float,
    reward_risk: float,
    risk_pct: float,
    n_trades: int,
    ruin_level: float = 0.5,
    compounding: bool = True,
    target_level: float | None = None,
    n_sims: int = 10_000,
    seed: int | None = None,
) -> RuinResult:
    """Simulate `n_sims` accounts trading `n_trades` times each.

    - ruin_level: balance (as a fraction of the start) that counts as ruin. 0.5 = lost half.
    - compounding: True risks risk_pct of the *current* balance each trade;
      False risks risk_pct of the *starting* balance (a fixed amount).
    - target_level: optional balance at which an account stops trading (e.g. 2.0 = doubled).
      Used for the textbook check, where play stops at ruin or at the target.

    An account stops trading as soon as it is ruined (or hits the target).
    """
    if not 0 < win_rate < 1:
        raise ValueError("win_rate must be between 0 and 1")
    if not 0 < risk_pct < 100:
        raise ValueError("risk_pct must be between 0 and 100")

    rng = np.random.default_rng(seed)
    risk = risk_pct / 100

    # One row per simulated account, one column per trade: True = win.
    wins = rng.random((n_sims, n_trades)) < win_rate

    if compounding:
        # Each trade multiplies the balance: x(1 + risk*R) on a win, x(1 - risk) on a loss.
        growth = np.where(wins, 1 + risk * reward_risk, 1 - risk)
        balance = np.cumprod(growth, axis=1)
    else:
        # Each trade adds or subtracts a fixed amount of the starting balance.
        change = np.where(wins, risk * reward_risk, -risk)
        balance = 1 + np.cumsum(change, axis=1)

    # Put the starting balance (1.0) in front, so column t = balance after t trades.
    balance = np.hstack([np.ones((n_sims, 1)), balance])

    # When did each account stop? First trade at ruin (or target); otherwise the last trade.
    never = n_trades + 1
    hit_ruin = balance <= ruin_level + EPS
    first_ruin = np.where(hit_ruin.any(axis=1), hit_ruin.argmax(axis=1), never)
    if target_level is not None:
        hit_target = balance >= target_level - EPS
        first_target = np.where(hit_target.any(axis=1), hit_target.argmax(axis=1), never)
    else:
        first_target = np.full(n_sims, never)
    ruined = first_ruin < first_target
    stop = np.minimum(np.minimum(first_ruin, first_target), n_trades)

    rows = np.arange(n_sims)
    final = balance[rows, stop]

    # Worst drawdown, only counting trades up to the stopping point.
    running_peak = np.maximum.accumulate(balance, axis=1)
    drawdown = 1 - balance / running_peak
    still_trading = np.arange(n_trades + 1)[None, :] <= stop[:, None]
    max_drawdown = np.where(still_trading, drawdown, 0.0).max(axis=1)

    # For the fan chart: freeze each account's balance once it has stopped trading,
    # then take the 5th / 50th / 95th percentile across accounts after every trade.
    frozen = np.where(still_trading, balance, final[:, None])
    percentile_paths = np.percentile(frozen, [5, 50, 95], axis=0)

    p = float(ruined.mean())
    return RuinResult(
        prob_ruin=p,
        std_error=float(np.sqrt(p * (1 - p) / n_sims)),
        median_final=float(np.median(final)),
        p5_final=float(np.percentile(final, 5)),
        p95_final=float(np.percentile(final, 95)),
        median_max_drawdown=float(np.median(max_drawdown)),
        n_sims=n_sims,
        percentile_paths=percentile_paths,
        max_drawdowns=max_drawdown,
    )


def gamblers_ruin(win_rate: float, units: int, target_units: int | None = None) -> float:
    """Textbook probability of ruin for fixed 1-unit bets with a 1:1 payoff.

    - units: how many losing trades in a row the account can survive (e.g. 10% risk -> 10).
    - target_units: stop when the account reaches this many units. None = play forever.

    With q = 1 - p and r = q / p:
        play forever:  P(ruin) = r^units if p > 0.5, else 1 (a losing or even game always ruins)
        with a target: P(ruin) = (r^units - r^target) / (1 - r^target)
        and if p = 0.5 exactly: P(ruin) = 1 - units / target
    """
    p, q = win_rate, 1 - win_rate
    if target_units is None:
        return (q / p) ** units if p > 0.5 else 1.0
    if abs(p - 0.5) < 1e-12:
        return 1 - units / target_units
    r = q / p
    return (r**units - r**target_units) / (1 - r**target_units)


def _defaults() -> dict:
    """Default strategy from config.toml's [ruin] section."""
    import tomllib

    with open(REPO_ROOT / "config.toml", "rb") as f:
        return tomllib.load(f)["ruin"]


def main(argv: list[str] | None = None) -> int:
    d = _defaults()
    parser = argparse.ArgumentParser(description="Monte Carlo risk of ruin")
    parser.add_argument("--win-rate", type=float, default=d["win_rate"])
    parser.add_argument("--reward-risk", type=float, default=d["reward_risk"])
    parser.add_argument("--risk-pct", type=float, default=d["risk_pct"])
    parser.add_argument("--trades", type=int, default=d["n_trades"])
    parser.add_argument("--ruin-pct", type=float, default=d["ruin_pct"])
    parser.add_argument("--fixed", action="store_true", help="risk a fixed amount instead of compounding")
    parser.add_argument("--sims", type=int, default=d["n_sims"])
    parser.add_argument("--seed", type=int, default=d["seed"])
    a = parser.parse_args(argv)

    compounding = d["compounding"] and not a.fixed
    res = simulate(
        a.win_rate, a.reward_risk, a.risk_pct, a.trades,
        ruin_level=a.ruin_pct / 100, compounding=compounding, n_sims=a.sims, seed=a.seed,
    )
    edge = a.win_rate * a.reward_risk - (1 - a.win_rate)
    print(
        f"Strategy: {a.win_rate:.0%} win rate, {a.reward_risk:g}R payoff, {a.risk_pct:g}% risk per trade, "
        f"{a.trades} trades, {'compounding' if compounding else 'fixed size'}"
    )
    print(f"Expected value per trade: {edge:+.2f}R")
    print()
    print(f"Chance of falling to {a.ruin_pct:g}% of the account: {res.prob_ruin:.1%} (± {res.std_error:.1%})")
    print(f"Median final balance: {res.median_final:.2f}x start "
          f"(5th to 95th percentile: {res.p5_final:.2f}x to {res.p95_final:.2f}x)")
    print(f"Median worst drawdown: {res.median_max_drawdown:.1%}")
    print(f"({res.n_sims:,} simulated runs)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
