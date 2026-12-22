"""Pregame features must not move when that day's results, or anything later, change."""
import math
import random
from datetime import date, timedelta

import db

TEAMS = ["MIN", "DAL", "CHI", "NYR", "LAK", "BOS"]
CUTOFF = date(2024, 12, 1)
KEEP_STARTERS = "game_id IN (SELECT game_id FROM games WHERE game_date = ?)"


def season(mem):
    rng, gid = random.Random(1), 0
    for i in range(80):
        day = date(2024, 10, 10) + timedelta(i)
        teams = rng.sample(TEAMS, 4)
        for home, away in (teams[:2], teams[2:]):
            gid += 1
            goalies = [10 * TEAMS.index(t) + rng.choice([1, 1, 2]) for t in (home, away)]
            mem.game(gid, f"{day + timedelta(1)} 00:00", home, away, goalies=goalies, score=rng.sample(range(7), 2))
            mem.shots(gid, goalies[0], 10, rng.random() / 5, is_home=False)
            mem.shots(gid, goalies[1], 10, rng.random() / 5, first=100)


def pregame(con):
    db.features(con)
    return con.execute("""
        SELECT s.*, t.* EXCLUDE (game_id, team), q.* EXCLUDE (game_id, team), e.home_elo, e.away_elo
        FROM team_schedule s JOIN team_starter t USING (game_id, team) JOIN goalie_quality q USING (game_id, team)
        JOIN elo e USING (game_id) WHERE game_date <= ? ORDER BY game_id, team""", [CUTOFF]).fetchall()


def same(a, b):
    return len(a) == len(b) and all(
        math.isclose(x, y, abs_tol=1e-9) if isinstance(x, float) and isinstance(y, float) else x == y
        for r, s in zip(a, b) for x, y in zip(r, s))


def test_pregame_features_ignore_the_day_and_the_future(mem):
    season(mem)
    before = pregame(mem.con)
    assert len(before) > 150
    for table in ("goalies", "shots", "games"):
        mem.con.execute(f"DELETE FROM {table} WHERE game_id IN (SELECT game_id FROM games WHERE game_date > ?)", [CUTOFF])
    mem.con.execute("UPDATE games SET home_score = 99, away_score = 0 WHERE game_date = ?", [CUTOFF])
    mem.con.execute(f"UPDATE goalies SET toi_sec = 1, goals_against = 99 WHERE {KEEP_STARTERS}", [CUTOFF])
    mem.con.execute(f"UPDATE shots SET xg = 0.99, is_goal = TRUE WHERE {KEEP_STARTERS}", [CUTOFF])
    assert same(pregame(mem.con), before)

    # The same edit one day earlier must be noticed, or this test proves nothing.
    mem.con.execute("UPDATE games SET home_score = 99, away_score = 0 WHERE game_date = ?", [CUTOFF - timedelta(1)])
    assert not same(pregame(mem.con), before)
