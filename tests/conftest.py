from datetime import datetime
from zoneinfo import ZoneInfo

import duckdb
import pytest

import db

UTC = ZoneInfo("UTC")


class Mem:
    """An in-memory database filled with hand-built games."""

    def __init__(self):
        self.con = duckdb.connect()
        db.create(self.con)

    def game(self, gid, utc, home, away, *, venue=None, tz=None, score=(3, 2), season=2024, game_type=2, goalies=(1, 2)):
        """utc is 'YYYY-MM-DD HH:MM'. venue and tz are only for games away from the home arena."""
        if venue is None:
            [(tz,)] = self.con.execute(
                "SELECT tz FROM arenas WHERE team = ? AND ? BETWEEN first_season AND last_season", [home, season]).fetchall()
        start = datetime.fromisoformat(utc)
        day = start.replace(tzinfo=UTC).astimezone(ZoneInfo(tz)).date()
        self.con.execute("INSERT INTO games VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'REG')",
                         [gid, season, game_type, day, start, venue or "home arena", tz, home, away, *score])
        for team, goalie, against in ((home, goalies[0], score[1]), (away, goalies[1], score[0])):
            self.con.execute("INSERT INTO goalies VALUES (?, ?, ?, 'x', TRUE, 3600, ?)", [gid, team, goalie, against])

    def shots(self, gid, goalie, n, xg, *, is_home=True, first=1):
        self.con.executemany("INSERT INTO shots VALUES (?, ?, 2024, 1, ?, ?, FALSE, ?, 5, 5, 0, FALSE)",
                             [[gid, first + i, is_home, goalie, xg] for i in range(n)])

    def rows(self, table, team, cols):
        db.features(self.con)
        return self.con.execute(f"SELECT {cols} FROM {table} JOIN games USING (game_id) WHERE team = ? "
                                "ORDER BY games.start_time_utc", [team]).fetchall()


@pytest.fixture
def mem():
    m = Mem()
    yield m
    m.con.close()
