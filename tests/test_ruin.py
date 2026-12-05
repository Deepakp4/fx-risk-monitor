"""Day 3 check from PLAN.md: the simulation matches the textbook formula within 2%.

"Within 2%" is read as 2 percentage points (e.g. 11.85% +/- 2). See the PR for why.
"""

import numpy as np
import pytest

from src.ruin import gamblers_ruin, simulate

TOLERANCE = 0.02  # 2 percentage points


@pytest.mark.parametrize(
    "win_rate, units",
    [
        (0.55, 10),  # 55% wins, risk 10% of the start per trade
        (0.60, 5),   # 60% wins, risk 20%
        (0.50, 10),  # a fair coin: ruin and doubling are equally likely
        (0.52, 20),  # a small edge, 5% risk
    ],
)
def test_simulation_matches_gamblers_ruin(win_rate: float, units: int) -> None:
    """Fixed 1:1 bets, stop at zero or at double: the textbook case."""
    formula = gamblers_ruin(win_rate, units, target_units=2 * units)
    sim = simulate(
        win_rate,
        reward_risk=1.0,
        risk_pct=100 / units,
        n_trades=3000,         # long enough that every run ends at ruin or at the target
        ruin_level=0.0,
        compounding=False,
        target_level=2.0,
        n_sims=10_000,
        seed=1,
    )
    assert abs(sim.prob_ruin - formula) < TOLERANCE


def test_formula_hand_calculation() -> None:
    # q/p = 0.45/0.55; ((q/p)^10 - (q/p)^20) / (1 - (q/p)^20) = 0.1185 (worked by hand)
    assert gamblers_ruin(0.55, 10, 20) == pytest.approx(0.1185, abs=1e-4)


def test_formula_without_target() -> None:
    assert gamblers_ruin(0.55, 10) == pytest.approx((0.45 / 0.55) ** 10)
    assert gamblers_ruin(0.50, 10) == 1.0  # a fair game played forever always ruins
    assert gamblers_ruin(0.45, 10) == 1.0


def test_fair_game_with_target_is_linear() -> None:
    assert gamblers_ruin(0.5, 3, 10) == pytest.approx(0.7)


def test_same_seed_same_answer() -> None:
    a = simulate(0.45, 1.5, 2, 200, seed=7, n_sims=2000)
    b = simulate(0.45, 1.5, 2, 200, seed=7, n_sims=2000)
    assert a == b


def test_bigger_risk_means_more_ruin() -> None:
    small = simulate(0.45, 1.5, 2, 500, seed=3, n_sims=5000)
    big = simulate(0.45, 1.5, 5, 500, seed=3, n_sims=5000)
    assert big.prob_ruin > small.prob_ruin


def test_hopeless_strategy_is_almost_always_ruined() -> None:
    res = simulate(0.30, 1.0, 10, 500, seed=3, n_sims=5000)
    assert res.prob_ruin > 0.99


def test_account_stops_at_ruin() -> None:
    # Fixed 10% bets with ruin at 50%: a ruined account ends at exactly 0.5, never below.
    res = simulate(0.30, 1.0, 10, 500, ruin_level=0.5, compounding=False, seed=3, n_sims=2000)
    assert res.median_final == pytest.approx(0.5)
    assert res.p5_final == pytest.approx(0.5)


def test_always_winning_has_no_drawdown() -> None:
    res = simulate(0.9999999, 1.0, 1, 100, seed=3, n_sims=500)
    assert res.prob_ruin == 0
    assert res.median_max_drawdown == 0
    assert res.median_final == pytest.approx(1.01**100)


def test_bad_inputs_are_rejected() -> None:
    with pytest.raises(ValueError):
        simulate(1.2, 1.0, 1, 10)
    with pytest.raises(ValueError):
        simulate(0.5, 1.0, 150, 10)


def test_std_error_formula() -> None:
    res = simulate(0.5, 1.0, 10, 50, ruin_level=0.0, compounding=False, seed=5, n_sims=4000)
    p = res.prob_ruin
    assert res.std_error == pytest.approx(np.sqrt(p * (1 - p) / 4000))


def test_percentile_paths_shape_and_order() -> None:
    res = simulate(0.45, 1.5, 2, 100, seed=3, n_sims=2000)
    low, mid, high = res.percentile_paths
    assert res.percentile_paths.shape == (3, 101)
    assert low[0] == mid[0] == high[0] == 1.0  # everyone starts at 1.0
    assert (low <= mid).all() and (mid <= high).all()
    assert mid[-1] == pytest.approx(res.median_final)


def test_max_drawdowns_one_per_run_and_match_the_median() -> None:
    res = simulate(0.45, 1.5, 2, 100, seed=3, n_sims=2000)
    assert res.max_drawdowns.shape == (2000,)
    assert ((res.max_drawdowns >= 0) & (res.max_drawdowns <= 1)).all()
    assert np.median(res.max_drawdowns) == pytest.approx(res.median_max_drawdown)
