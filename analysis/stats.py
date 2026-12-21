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


def ols_many(X, Y, game):
    """Least squares of several outcomes on the same columns. Returns an array (1 + draws, columns, outcomes)."""
    X, Y = np.asarray(X, dtype=float), np.asarray(Y, dtype=float)
    (n, p), q = X.shape, Y.shape[1]
    products = by_game(np.hstack([np.einsum("ni,nj->nij", X, X).reshape(n, p * p),
                                  np.einsum("ni,nj->nij", X, Y).reshape(n, p * q)]), game)
    sums = np.vstack([products.sum(0), resample(products)])
    return np.linalg.solve(sums[:, :p * p].reshape(-1, p, p), sums[:, p * p:].reshape(-1, p, q))


def save(name, rows):
    """Write one script's numbers to results/, rounded so reruns match."""
    path = ROOT / "results" / f"{name}.json"
    path.parent.mkdir(exist_ok=True)
    clean = [{k: round(float(v), 4) if isinstance(v, (float, np.floating)) else v for k, v in r.items()} for r in rows]
    path.write_text(json.dumps(clean, indent=1) + "\n")


def logit(X, y, w=None, start=None, steps=25):
    """Logistic regression by Newton's method, with optional row weights."""
    w = np.ones(len(y)) if w is None else w
    beta = np.zeros(X.shape[1]) if start is None else start.copy()
    for _ in range(steps):
        p = 1 / (1 + np.exp(-X @ beta))
        move = np.linalg.solve((X * (w * p * (1 - p))[:, None]).T @ X, X.T @ (w * (y - p)))
        beta += move
        if np.abs(move).max() < 1e-8:
            break
    return beta


def draw_weights(n, draws=DRAWS, seed=0, cluster=None):
    """How often each row is drawn in each resample. cluster resamples whole groups of rows instead of single rows."""
    rng = np.random.default_rng(seed)
    if cluster is None:
        cluster, k = np.arange(n), n
    else:
        cluster = np.unique(cluster, return_inverse=True)[1]
        k = cluster.max() + 1
    for _ in range(draws):
        yield np.bincount(rng.integers(0, k, k), minlength=k)[cluster].astype(float)
