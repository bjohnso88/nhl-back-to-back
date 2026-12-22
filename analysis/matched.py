"""Matched comparison for goalies who start both nights: uv run python -m analysis.matched

Each back-to-back start is compared with the five most similar starts by rested teams: same venue, within a season,
opponent equally rested, and closest on Elo difference and both goalies' ratings.
"""
import numpy as np
import pandas as pd

from analysis.stats import DRAWS, interval, save
from analysis.where import load

NEIGHBOURS = 5


def match(treated, pool, outcomes):
    """Treated minus the average of its matches, per treated row."""
    scale = pool[["elo_gap", "goalie_gsax100", "opp_goalie"]].std().values
    diffs, distance = [], []
    for key, t in treated.groupby(["is_home", "opp_b2b", "season"]):
        p = pool[(pool.is_home == key[0]) & (pool.opp_b2b == key[1]) & pool.season.between(key[2] - 1, key[2] + 1)]
        a, b = (x[["elo_gap", "goalie_gsax100", "opp_goalie"]].values / scale for x in (t, p))
        far = np.sqrt(((a[:, None] - b[None]) ** 2).sum(-1))
        near = np.argpartition(far, NEIGHBOURS, axis=1)[:, :NEIGHBOURS]
        diffs.append(t[outcomes].values - p[outcomes].values[near].mean(1))
        distance.append(np.take_along_axis(far, near, 1).mean(1))
    return np.concatenate(diffs), np.concatenate(distance)


def main():
    d = load()

    def swap(x):  # rows come in pairs, so the opponent is the neighbour
        return np.asarray(x).reshape(-1, 2)[:, ::-1].ravel()

    d["elo_gap"], d["opp_goalie"], d["opp_b2b"] = d.elo - swap(d.elo), swap(d.goalie_gsax100), swap(d.back_to_back)
    d["win_points"] = 100.0 * d.win
    # xG runs high or low by season, so goaltending is measured against that season's average.
    d["goaltending"] -= d.groupby("season").goaltending.transform("mean")
    same = d.same.fillna(False).astype(bool)
    outcomes, rows = ["win_points", "goal_diff", "chances", "goaltending"], []
    rested = d[~d.back_to_back & d.rest_days.notna()]
    for label, treated in {"same goalie": d[same], "other goalie": d[d.back_to_back & ~same]}.items():
        diff, distance = match(treated, rested, outcomes)
        rng = np.random.default_rng(0)
        draws = np.stack([diff[rng.integers(0, len(diff), len(diff))].mean(0) for _ in range(DRAWS)])
        lo, hi = interval(draws)
        rows += [{"what": o, "group": label, "value": diff[:, i].mean(), "lo": lo[i], "hi": hi[i], "n": len(diff),
                  "match_distance": distance.mean()} for i, o in enumerate(outcomes)]
    save("matched", rows)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    print(main().round(3).to_string(index=False))
