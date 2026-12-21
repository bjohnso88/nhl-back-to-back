"""Shared statistics. Uncertainty always comes from resampling whole games, so a game's two rows stay together."""
import json

import numpy as np

from db import ROOT

DRAWS = 2000


def resample(per_game, draws=DRAWS, seed=0):
    """Bootstrap totals of a (games x k) array: a (draws x k) array."""
    rng, n, out = np.random.default_rng(seed), len(per_game), []
    for _ in range(0, draws, 100):
        weights = np.stack([np.bincount(rng.integers(0, n, n), minlength=n) for _ in range(100)])
        out.append(weights @ per_game)
    return np.concatenate(out)[:draws]


def by_game(values, game):
    """Add up rows (n x k) within each game."""
    ids, index = np.unique(game, return_inverse=True)
    out = np.zeros((len(ids), values.shape[1]))
    np.add.at(out, index, values)
    return out


def interval(draws):
    return np.percentile(draws, [2.5, 97.5], axis=0)


def group_means(y, groups, game):
    """Mean of y in each group with a bootstrap interval. groups is an (n x k) array of 0/1 columns."""
    groups = np.asarray(groups, dtype=float)
    sums = by_game(np.hstack([groups * np.asarray(y, dtype=float)[:, None], groups]), game)
    k = groups.shape[1]
    draws = resample(sums)
    return sums[:, :k].sum(0) / sums[:, k:].sum(0), draws[:, :k] / draws[:, k:]


def ols(X, y, game):
    """Least squares. Returns the coefficients, their bootstrap draws, and the naive standard errors."""
    X, y = np.asarray(X, dtype=float), np.asarray(y, dtype=float)
    n, p = X.shape
    beta = np.linalg.solve(X.T @ X, X.T @ y)
    residual = y - X @ beta
    naive = np.sqrt(np.diag(np.linalg.inv(X.T @ X)) * (residual @ residual) / (n - p))
    products = by_game(np.hstack([np.einsum("ni,nj->nij", X, X).reshape(n, p * p), X * y[:, None]]), game)
    draws = resample(products)
    return beta, np.linalg.solve(draws[:, :p * p].reshape(-1, p, p), draws[:, p * p:, None])[..., 0], naive


def save(name, rows):
    """Write one script's numbers to results/, rounded so reruns match."""
    path = ROOT / "results" / f"{name}.json"
    path.parent.mkdir(exist_ok=True)
    clean = [{k: round(float(v), 4) if isinstance(v, (float, np.floating)) else v for k, v in r.items()} for r in rows]
    path.write_text(json.dumps(clean, indent=1) + "\n")
