import numpy as np
import pytest
import statsmodels.api as sm

from analysis.charest import jet_lag
from analysis.stats import group_means, interval, ols


def test_jet_lag_without_going_home():
    # Three zones west, a second game there two days later, then home the next day with the body partly adjusted.
    # The night before a game does not count in the first case, so two days between games take off one zone.
    assert jet_lag([10, 12, 13], [-3, -3, 0], False, 0) == [3, 2, -1]
    assert jet_lag([10, 12, 13], [-3, -3, 0], False, 1) == [2, 0, -2]


def test_jet_lag_going_home_first():
    assert jet_lag([10, 13], [-3, -3], True, 0) == [3, 3]      # home in between, then out again
    assert jet_lag([10, 12], [-3, -3], True, 0) == [3, 2]      # too close together to go home


@pytest.fixture
def games():
    """Mirrored team rows: each game appears twice with the outcome's sign flipped."""
    rng = np.random.default_rng(3)
    x = rng.normal(size=1500)
    y = 0.4 * x + rng.normal(size=1500)
    return np.r_[x, -x], np.r_[y, -y], np.r_[np.arange(1500), np.arange(1500)]


def test_ols_matches_statsmodels_with_game_clusters(games):
    x, y, game = games
    X = np.column_stack([np.ones(len(x)), x])
    beta, draws, naive = ols(X, y, game)
    plain = sm.OLS(y, X).fit()
    clustered = plain.get_robustcov_results("cluster", groups=game)
    assert beta == pytest.approx(plain.params) and naive == pytest.approx(plain.bse)
    assert draws[:, 1].std() == pytest.approx(clustered.bse[1], rel=0.06)
    assert draws[:, 1].std() > 1.3 * naive[1]                   # treating the copies as new data overstates certainty


def test_group_means(games):
    x, y, game = games
    mean, draws = group_means(y, np.column_stack([x > 0, x <= 0]), game)
    assert mean == pytest.approx([y[x > 0].mean(), y[x <= 0].mean()])
    lo, hi = interval(draws)
    se = y[x > 0].std() / np.sqrt((x > 0).sum())
    assert (hi - lo)[0] == pytest.approx(3.92 * se, rel=0.1)
