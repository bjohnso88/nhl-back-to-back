"""Travel and time zones, after Charest et al. 2022 (J Sci Med Sport 25:1008): uv run python -m analysis.charest

A reconstruction from the abstract; the full text is paywalled. What the abstract gives: 2013-14 to 2019-20, both teams'
rows for each game, time-zone change (east -1, west +1), jet lag that fades one zone a day (version A travels the day
before each game, version B favours being home), distance, and season points as the only control it names.
What it leaves open, so we run each way: whether the night before a game counts as a day of adjusting, and home ice.
Our guesses: distance in thousands of miles; version B goes home when the next game is 3 or more days away.
"""
import numpy as np
import pandas as pd

import db
from analysis.stats import interval, ols, save

VERSIONS = [("A", 0), ("A", 1), ("B", 0), ("B", 1)]
MILES = 1.609344 * 1000  # km in a thousand miles
PUBLISHED = {"goal_diff": {"distance": -0.14, "jet_lag_sq": -0.15}, "save_pct_vs_expected": {"distance": -0.18, "jet_lag_sq": 0.12}}


def fade(lag, days):
    """Move jet lag toward zero by one time zone a day."""
    return np.sign(lag) * max(abs(lag) - days, 0)


def jet_lag(day, offset, home_first, night):
    """Jet lag at each game of one team-season. offset is the venue's hours ahead of home; west of the body is positive.
    night is how many zones the night before the game takes off: 0 or 1."""
    lag, place, last, out = 0.0, 0.0, None, []
    for d, o in zip(day, offset):
        gap = d - last if last is not None else 30
        if home_first and gap >= 3:            # home the day after the last game, out again the day before this one
            lag, place = fade(lag + place, gap - 2), 0.0
        else:
            lag = fade(lag, gap - 1)           # stay put until the day before
        lag = fade(lag + place - o, night)     # travel the day before
        place, last = o, d
        out.append(lag)
    return out


def load():
    with db.connect() as con:
        d = con.execute("""
            WITH pts AS (
                SELECT season, team, sum(CASE WHEN win THEN 2 WHEN end_type <> 'REG' THEN 1 ELSE 0 END) AS points
                FROM team_games GROUP BY ALL),
            net AS (  -- save percentage on unblocked shots, minus expected
                SELECT game_id, is_home, 100 * avg(xg - is_goal::INT) AS above
                FROM shots WHERE NOT empty_net GROUP BY ALL)
            SELECT t.game_id, t.season, t.team, t.is_home, t.back_to_back, o.back_to_back AS opp_b2b, t.travel_km, t.tz_shift,
                   epoch(t.game_date) / 86400 AS day, t.local_hour - t.body_clock_hour AS clock_gap,
                   t.goals_for - t.goals_against AS goal_diff, n.above AS save_pct_vs_expected,
                   p.points - q.points AS points_diff, t.elo - o.elo AS elo_diff
            FROM team_games t JOIN team_games o ON o.game_id = t.game_id AND o.team = t.opponent
            JOIN pts p ON p.season = t.season AND p.team = t.team JOIN pts q ON q.season = t.season AND q.team = t.opponent
            LEFT JOIN net n ON n.game_id = t.game_id AND n.is_home <> t.is_home
            ORDER BY t.season, t.team, t.start_time_utc""").df()
    d["offset"] = (d.clock_gap + 12) % 24 - 12
    trips = [(g.day.astype(int).values, g.offset.values) for _, g in d.groupby(["season", "team"], sort=False)]
    for version, night in VERSIONS:
        d[f"lag_{version}{night}"] = np.concatenate([jet_lag(*t, version == "B", night) for t in trips])
    return d


def z(x):
    return (x - x.mean()) / x.std()


def run(d, outcome, X, labels):
    beta, draws, naive = ols(np.column_stack([np.ones(len(d)), *X.values()]), d[outcome], d.game_id)
    lo, hi = interval(draws)
    return [labels | {"outcome": outcome, "term": t, "value": beta[i], "lo": lo[i], "hi": hi[i], "naive_se": naive[i],
                      "boot_se": draws[:, i].std(), "n_rows": len(d)} for i, t in enumerate(X, 1)]


def fit(d, outcome, strength, home, version=("B", 0), rest=False):
    """Distance, squared jet lag and their product, plus the controls asked for."""
    d = d[d[outcome].notna()]
    X = {"distance": d.travel_km / MILES, "jet_lag_sq": d["lag_{}{}".format(*version)] ** 2}
    X |= {"interaction": X["distance"] * X["jet_lag_sq"], strength: z(d[f"{strength}_diff"])}
    if home:
        X["home"] = d.is_home
    if rest:
        X |= {"back_to_back": d.back_to_back, "opp_b2b": d.opp_b2b}
    return run(d, outcome, X, {"model": "charest", "strength": strength, "home_term": home, "rest_terms": rest,
                               "jet_lag_version": version[0], "night_counts": version[1]})


def direction(d, strength, venue):
    """Goals per time zone crossed since the last game, east and west separately, with distance held fixed."""
    X = {"per_zone_east": d.tz_shift.clip(0, 3), "per_zone_west": (-d.tz_shift).clip(0, 3),
         "distance": d.travel_km / MILES, strength: z(d[f"{strength}_diff"])}
    if venue == "all, home term":
        X["home"] = d.is_home
    return run(d, "goal_diff", X, {"model": "direction", "strength": strength, "venue": venue})


def main():
    d, rows = load(), []
    # The current season is left out: its points totals are not final.
    for sample, s in {"2013-14 to 2019-20": d[d.season.between(2013, 2019)], "2010-11 to 2025-26": d[d.season <= 2025]}.items():
        part = []
        for strength in ("points", "elo"):
            for home in (False, True):
                for version in VERSIONS:
                    part += fit(s, "goal_diff", strength, home, version)
                part += fit(s, "save_pct_vs_expected", strength, home)
            part += fit(s, "goal_diff", strength, True, rest=True)
            for venue, keep in {"all, no home term": s.travel_km >= 0, "all, home term": s.travel_km >= 0,
                                "away teams": ~s.is_home, "home teams": s.is_home}.items():
                part += direction(s[keep], strength, venue)
        rows += [{"sample": sample} | r for r in part]
    save("charest", rows)
    return pd.DataFrame(rows), d


if __name__ == "__main__":
    out, d = main()
    s = d[d.season.between(2013, 2019)]
    print(f"{len(s)} rows, {s.game_id.nunique()} games; the paper reports 17088. Published: {PUBLISHED}")
    print("average distance: home {:.0f} km, away {:.0f} km".format(s[s.is_home].travel_km.mean(), s[~s.is_home].travel_km.mean()))
    out["estimate"] = [f"{v:+.3f} [{a:+.3f}, {b:+.3f}]" for v, a, b in zip(out.value, out.lo, out.hi)]
    c = out[out.model == "charest"]
    print(c[c.term.isin(["distance", "jet_lag_sq", "back_to_back"])].pivot_table(
        index=["sample", "outcome", "strength", "home_term", "rest_terms", "jet_lag_version", "night_counts"],
        columns="term", values="estimate", aggfunc="first").to_string())
    c = out[(out.model == "direction") & ~out.term.isin(["points", "elo"])]
    print(c.pivot_table(index=["sample", "strength", "venue"], columns="term", values="estimate", aggfunc="first").to_string())
