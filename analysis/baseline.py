"""Raw win rate and goal difference by days of rest: uv run python -m analysis.baseline"""
import numpy as np
import pandas as pd

import db
from analysis.stats import group_means, interval, save

BUCKETS = ["0", "1", "2", "3+", "opener"]
# nhlscraper's back-to-back vignette, 2005-06 on: all teams, away, home
PUBLISHED = {"0": (0.450, 0.422, 0.509), "1": (0.508, 0.461, 0.550), "2": (0.521, 0.480, 0.557), "3+": (0.501, 0.466, 0.526)}


def load():
    with db.connect() as con:
        d = con.execute("""
            SELECT game_id, season, is_home, end_type, win, goals_for - goals_against AS goal_diff,
                   CASE WHEN rest_days IS NULL THEN 'opener' WHEN rest_days >= 3 THEN '3+' ELSE rest_days::VARCHAR END AS rest
            FROM team_games""").df()
    d["reg_win"] = d.win & (d.end_type == "REG")
    return d


def table(d, outcome, label):
    """One row per rest bucket and venue, plus the gap between zero and one day of rest."""
    rows = []
    for v, (venue, keep) in enumerate({"all": d.win | ~d.win, "away": ~d.is_home, "home": d.is_home}.items()):
        s = d[keep]
        groups = np.stack([s.rest == b for b in BUCKETS], axis=1)
        mean, draws = group_means(s[outcome], groups, s.game_id)
        lo, hi = interval(draws)
        for i, b in enumerate(BUCKETS):
            row = {"what": label, "venue": venue, "rest": b, "value": mean[i], "lo": lo[i], "hi": hi[i], "n": int(groups[:, i].sum())}
            if outcome == "win" and b in PUBLISHED and label == "win rate":
                row["published"] = PUBLISHED[b][v]
            rows.append(row)
        lo, hi = interval(draws[:, 0] - draws[:, 1])
        rows.append({"what": label, "venue": venue, "rest": "0 minus 1", "value": mean[0] - mean[1], "lo": lo, "hi": hi, "n": len(s)})
    return rows


def gap():
    """Do the seasons before ours explain the gap to the published zero-rest rates? Uses the 2008-10 warm-up seasons
    for this comparison only. The published sample runs 2005-06 to 2025-26, so subtracting ours leaves 2005-06 to 2009-10."""
    published = {"all": (8648, 0.450), "away": (5895, 0.422), "home": (2753, 0.509)}
    with db.connect() as con:
        d = con.execute("""
            SELECT season, is_home, (home_score > away_score) = is_home AS win
            FROM team_schedule JOIN games USING (game_id, season) WHERE back_to_back AND season <= 2025""").df()
    rows = []
    for venue, keep in {"all": d.win | ~d.win, "away": ~d.is_home, "home": d.is_home}.items():
        ours, early = (d[keep & s].win for s in (d.season >= 2010, d.season < 2010))
        n = published[venue][0] - len(ours)
        rows.append({"what": "zero-rest gap check", "venue": venue, "ours_2010_2025": ours.mean(), "published": published[venue][1],
                     "implied_2005_2009": (published[venue][0] * published[venue][1] - ours.sum()) / n, "implied_n": n,
                     "measured_2008_2009": early.mean(), "measured_n": len(early)})
    return rows


def main():
    d = load()
    rows = table(d, "win", "win rate") + table(d, "goal_diff", "goal difference") + table(d, "reg_win", "regulation win rate")
    no_so = d[d.end_type != "SO"]
    rows += table(no_so, "win", "win rate without shootout games")
    for season, s in d.groupby("season"):
        b = s[s.rest == "0"]
        rows.append({"what": "win rate by season", "venue": "all", "rest": "0", "season": int(season),
                     "value": b.win.mean(), "n": len(b), "home_share": b.is_home.mean()})
    rows += gap()
    save("baseline", rows)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    print(main().round(3).to_string(index=False))
