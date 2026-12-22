import numpy as np
import pytest
import statsmodels.api as sm

from analysis.charest import jet_lag
from analysis.stats import group_means, interval, logit, ols, ols_many
from analysis.win_models import penalties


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


def test_logit_matches_statsmodels(games):
    x, y, _ = games
    X, won = np.column_stack([np.ones(len(x)), x]), (y > 0.2).astype(float)
    w = np.random.default_rng(0).integers(0, 3, len(x)).astype(float)
    assert logit(X, won) == pytest.approx(sm.Logit(won, X).fit(disp=0).params)
    assert logit(X, won, w) == pytest.approx(sm.GLM(won, X, sm.families.Binomial(), freq_weights=w).fit().params)


def test_planted_goalie_share_is_recovered():
    """Build games where a known part of the penalty runs through the goalie, and check the models find it."""
    rng, n = np.random.default_rng(5), 60000
    b2b = [(rng.random(n) < p).astype(float) for p in (0.2, 0.3)]
    goalie = [rng.normal(size=n) - 0.8 * b for b in b2b]             # weaker goalies on back-to-backs
    strength = 0.25 * (goalie[0] - goalie[1]) - 0.2 * (b2b[0] - b2b[1])  # 0.2 through the goalie, 0.2 fatigue
    won = (rng.random(n) < 1 / (1 + np.exp(-0.15 - strength))).astype(float)
    X = {"intercept": np.ones(n), "h_b2b": b2b[0], "a_b2b": b2b[1]}
    y, pair = (won, 1 - won), {"any": ("h_b2b", "a_b2b")}
    plain = penalties(X, y, pair, draws=40)["any", "all"]
    held = penalties(X | {"h_goalie": goalie[0], "a_goalie": goalie[1]}, y, pair, draws=40)["any", "all"]
    share = 1 - held / plain
    assert plain[0] == pytest.approx(-0.4 / 4, abs=0.015)
    assert share[0] == pytest.approx(0.5, abs=0.06) and share[1:].min() < 0.5 < share[1:].max()
    assert plain[1:].mean() == pytest.approx(plain[0], abs=0.003)


def test_ols_many_matches_one_at_a_time(games):
    x, y, game = games
    X = np.column_stack([np.ones(len(x)), x])
    many = ols_many(X, np.column_stack([y, 2 * y + x]), game)
    one, draws, _ = ols(X, y, game)
    assert many[0, :, 0] == pytest.approx(one) and many[1:, 1, 0] == pytest.approx(draws[:, 1])
    assert many[0, 1, 1] == pytest.approx(2 * one[1] + 1)
