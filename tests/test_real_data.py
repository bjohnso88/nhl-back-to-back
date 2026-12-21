"""The look-ahead check again, on the real database. Skipped until `uv run python -m ingest.run` has built it."""
import duckdb
import pandas as pd
import pytest

import db

RESULTS = ("end_type", "goals_", "win", "penalties_", "xg_")


def pregame(con, table, cutoff):
    df = con.execute(f"SELECT * FROM {table} WHERE game_date <= ? ORDER BY game_id, team", [cutoff]).df()
    return df[[c for c in df if not c.startswith(RESULTS)]]


@pytest.mark.skipif(not db.DB_PATH.exists(), reason="database not built")
@pytest.mark.parametrize("cutoff", ["2011-10-20", "2019-12-07", "2026-11-21"])
def test_pregame_columns_ignore_the_day_and_the_future(cutoff):
    con = duckdb.connect()
    con.execute(f"ATTACH '{db.DB_PATH}' AS real (READ_ONLY)")
    db.create(con)
    for table in ("games", "goalies", "shots", "team_xg"):
        con.execute(f"INSERT INTO {table} SELECT * FROM real.{table} "
                    "WHERE game_id IN (SELECT game_id FROM real.games WHERE game_date <= ?)", [cutoff])
    day = f"game_id IN (SELECT game_id FROM games WHERE game_date = '{cutoff}')"
    con.execute(f"UPDATE goalies SET toi_sec = 1, goals_against = 99 WHERE {day}")
    con.execute(f"UPDATE shots SET xg = 0.99, is_goal = TRUE WHERE {day}")
    con.execute(f"UPDATE games SET home_score = 99, away_score = 0, end_type = 'REG' WHERE {day}")
    db.features(con)
    want = pregame(con, "real.team_games", cutoff)
    assert (want.game_date.astype(str) == cutoff).sum() > 4 and "goalie_gsax100" in want
    pd.testing.assert_frame_equal(pregame(con, "team_games", cutoff), want, rtol=1e-9)
