"""Where the back-to-back penalty comes from: uv run python -m analysis.where

Splits a team's goal difference into pieces that add up exactly:
  chances      its expected goals minus the opponent's (skaters)
  goaltending  expected goals against minus goals its goalies allowed
  finishing    goals scored on the other goalie minus its own expected goals
  empty net    goals into empty nets, for minus against
Then the same for xG share, periods and penalties. Shootout goals are left out throughout.
"""
import numpy as np
import pandas as pd

import db
from analysis.stats import interval, ols_many, save
from analysis.win_models import ERAS, ROOKIE_SHOTS

SQL = """
WITH five AS (SELECT s.*, greatest(least(score_diff, 3), -3) AS state FROM shots s JOIN games USING (game_id, season)
              WHERE skaters_for = 5 AND skaters_against = 5 AND NOT empty_net AND game_type = 2 AND season >= 2010),
-- Trailing teams shoot more. Weight each shot so every score state counts like an average game at that venue.
st AS (SELECT state, is_home, sum(xg) AS xg FROM five GROUP BY ALL),
sh AS (SELECT is_home, sum(xg) / (SELECT sum(xg) FROM five) AS share FROM five GROUP BY ALL),
w AS (SELECT a.state, a.is_home, sh.share / (a.xg / (a.xg + b.xg)) AS w
      FROM st a JOIN st b ON b.state = -a.state AND b.is_home <> a.is_home JOIN sh ON sh.is_home = a.is_home),
adj AS (SELECT game_id, is_home, sum(xg * w) AS x, coalesce(sum(xg * w) FILTER (period = 1), 0) AS p1, coalesce(sum(xg * w) FILTER (period = 3), 0) AS p3
        FROM five JOIN w USING (state, is_home) GROUP BY ALL),
net AS (SELECT game_id, is_home, sum(xg) AS xg FROM shots WHERE NOT empty_net GROUP BY ALL),
allowed AS (SELECT game_id, team, sum(goals_against) AS ga FROM goalies GROUP BY ALL),
t AS (SELECT *, back_to_back AND goalie_id = lag(goalie_id) OVER (PARTITION BY season, team ORDER BY start_time_utc) AS same,
             goals_for - (end_type = 'SO' AND win)::INT AS gf, goals_against - (end_type = 'SO' AND NOT win)::INT AS ga FROM team_games)
SELECT t.*, nf.xg AS x_for, na.xg AS x_against, ma.ga AS allowed, oa.ga AS scored, af.x AS ax_for, aa.x AS ax_against,
       af.p1 AS p1_for, aa.p1 AS p1_against, af.p3 AS p3_for, aa.p3 AS p3_against
FROM t JOIN net nf ON nf.game_id = t.game_id AND nf.is_home = t.is_home JOIN net na ON na.game_id = t.game_id AND na.is_home <> t.is_home
JOIN adj af ON af.game_id = t.game_id AND af.is_home = t.is_home JOIN adj aa ON aa.game_id = t.game_id AND aa.is_home <> t.is_home
JOIN allowed ma ON ma.game_id = t.game_id AND ma.team = t.team JOIN allowed oa ON oa.game_id = t.game_id AND oa.team = t.opponent
WHERE t.xg_for IS NOT NULL ORDER BY t.game_id, t.is_home"""

PIECES = ["chances", "goaltending", "finishing", "empty_net"]


def load():
    with db.connect() as con:
        d = con.execute(SQL).df()
    d["goal_diff"] = d.gf - d.ga
    d["chances"] = d.x_for - d.x_against
    d["goaltending"] = d.x_against - d.allowed
    d["finishing"] = d.scored - d.x_for
    d["empty_net"] = (d.gf - d.scored) - (d.ga - d.allowed)
    assert np.allclose(d[PIECES].sum(axis=1), d.goal_diff)
    d["own_xg"], d["opp_xg"] = d.x_for, d.x_against
    d["xg_share_5v5"] = 100 * d.xg_for_5v5 / (d.xg_for_5v5 + d.xg_against_5v5)
    d["xg_share_5v5_adj"] = 100 * d.ax_for / (d.ax_for + d.ax_against)
    d["p1_xg_diff"], d["p3_xg_diff"] = d.p1_for - d.p1_against, d.p3_for - d.p3_against
    d["p3_minus_p1"] = d.p3_xg_diff - d.p1_xg_diff
    d["p1_xg_diff_raw"], d["p3_xg_diff_raw"] = d.xg_for_5v5_p1 - d.xg_against_5v5_p1, d.xg_for_5v5_p3 - d.xg_against_5v5_p3
    d["penalty_diff"] = d.penalties_taken - d.penalties_drawn
    return d


OUTCOMES = ["goal_diff", *PIECES, "own_xg", "opp_xg", "xg_share_5v5", "xg_share_5v5_adj", "p1_xg_diff", "p3_xg_diff", "p3_minus_p1",
            "p1_xg_diff_raw", "p3_xg_diff_raw", "penalty_diff", "penalties_taken", "penalties_drawn"]


def controls(d):
    """Elo, venue and both teams' schedules, as in model B. Rows come in pairs, so the opponent is the neighbour."""
    def swap(x):
        return np.asarray(x, dtype=float).reshape(-1, 2)[:, ::-1].ravel()

    rest = d.rest_days.astype(float).fillna(-1)
    own = {"rest2": rest == 2, "rest3": rest >= 3, "opener": rest == -1, "3in4": d.three_in_four, "4in6": d.four_in_six,
           "km": d.travel_km / 1000, "east": d.tz_shift.clip(0, 3), "west": (-d.tz_shift).clip(0, 3), "body": d.body_clock_hour - 19}
    X = {"one": np.ones(len(d)), "elo_diff": (d.elo - swap(d.elo)) / 100, "home": d.is_home}
    for c, v in own.items():
        X |= {c: v, f"opp_{c}": swap(v)}
    return X, swap


def fit(d, b2b):
    """Effect of each back-to-back column on every outcome, each season's average removed."""
    X, swap = controls(d)
    for c, v in b2b.items():
        X |= {c: v, f"opp_{c}": swap(v)}
    Y = d[OUTCOMES] - d.groupby("season")[OUTCOMES].transform("mean")
    beta = ols_many(np.column_stack([np.asarray(v, dtype=float) for v in X.values()]), Y, d.game_id)
    return {(c, o): beta[:, list(X).index(c), j] for c in b2b for j, o in enumerate(OUTCOMES)}


def main():
    d = load()
    same = d.same.fillna(False).astype(bool)
    assert (d.game_id.values.reshape(-1, 2)[:, 0] == d.game_id.values.reshape(-1, 2)[:, 1]).all()
    fits = {"all": fit(d, {"back-to-back": d.back_to_back}),
            "by goalie": fit(d, {"same goalie": same, "other goalie": d.back_to_back & ~same}),
            "by era": fit(d, {e: d.back_to_back & d.season.between(*span) for e, span in ERAS.items()})}
    fits["by goalie"] |= {("same minus other", o): fits["by goalie"]["same goalie", o] - fits["by goalie"]["other goalie", o] for o in OUTCOMES}
    old, new = "2010-11 to 2019-20", "2021-22 to 2025-26"
    fits["by era"] |= {(f"{new} minus {old}", o): fits["by era"][new, o] - fits["by era"][old, o] for o in OUTCOMES}
    rows = [{"what": "games", "value": d.game_id.nunique()}, {"what": "back-to-backs", "value": int(d.back_to_back.sum())},
            {"what": "back-to-backs, same goalie", "value": int(same.sum())},
            {"what": "back-to-backs, goalie with thin history", "value": 100 * (d[d.back_to_back].goalie_shots < ROOKIE_SHOTS).mean()}]
    for sample, result in fits.items():
        for (group, outcome), x in result.items():
            lo, hi = interval(x[1:])
            rows.append({"what": outcome, "sample": sample, "group": group, "value": x[0], "lo": lo, "hi": hi})
        for group in {g for g, _ in result if "minus" not in g}:
            for piece in PIECES:
                x = 100 * result[group, piece] / result[group, "goal_diff"]
                lo, hi = interval(x[1:])
                rows.append({"what": f"{piece} share of goal difference", "sample": sample, "group": group, "value": x[0], "lo": lo, "hi": hi})
    rows.sort(key=lambda r: (r.get("sample", ""), r["what"], r.get("group", "")))
    save("where", rows)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    out = main()
    out["estimate"] = [f"{v:+.3f} [{a:+.3f}, {b:+.3f}]" for v, a, b in zip(out.value, out.lo, out.hi)]
    print(out[out["sample"].isna()][["what", "value"]].to_string(index=False))
    for s in ("all", "by goalie", "by era"):
        print(out[out["sample"] == s].pivot_table(index="what", columns="group", values="estimate", aggfunc="first").to_string())
