"""Schedule, goalie and Elo features on hand-built games."""
import math

import pytest

from features.elo import rate


def test_rest_and_back_to_back(mem):
    mem.game(1, "2024-10-11 00:00", "MIN", "DAL")
    mem.game(2, "2024-10-12 00:30", "CHI", "MIN")
    mem.game(3, "2024-10-16 00:00", "MIN", "NSH")
    assert mem.rows("team_schedule", "MIN", "rest_days, back_to_back") == [(None, False), (0, True), (3, False)]
    assert mem.rows("team_schedule", "NSH", "rest_days") == [(None,)]


def test_rest_restarts_each_season(mem):
    mem.game(1, "2024-04-10 00:00", "MIN", "DAL", season=2023)
    mem.game(2, "2024-10-11 00:00", "MIN", "DAL")
    assert mem.rows("team_schedule", "MIN", "rest_days") == [(None,), (None,)]


def test_dense_stretches(mem):
    for gid, day in enumerate([1, 2, 4, 6, 12], 1):       # local evenings
        mem.game(gid, f"2024-11-{day + 1:02d} 00:30", "MIN", "DAL")
    rows = mem.rows("team_schedule", "MIN", "three_in_four, four_in_six")
    assert rows == [(False, False), (False, False), (True, False), (False, True), (False, False)]


def test_time_zones_and_road_trip(mem):
    mem.game(1, "2024-11-02 02:00", "LAK", "MIN")
    mem.game(2, "2024-11-04 00:00", "NYR", "MIN")         # the clocks changed in between
    mem.game(3, "2024-11-06 01:00", "MIN", "DAL")
    rows = mem.rows("team_schedule", "MIN", "tz_shift, road_trip_game, local_hour, body_clock_hour")
    assert rows == [(-2, 1, 19, 21), (3, 2, 19, 18), (-1, 0, 19, 19)]


def test_arizona_has_no_daylight_saving(mem):
    mem.game(1, "2023-03-02 02:00", "ARI", "MIN", season=2022)
    mem.game(2, "2023-03-21 00:30", "DAL", "ARI", season=2022)
    assert mem.rows("team_schedule", "ARI", "tz_shift") == [(0,), (2,)]


def test_overseas_game(mem):
    mem.game(1, "2026-12-13 00:00", "OTT", "NYR", season=2026)
    mem.game(2, "2026-12-18 18:00", "OTT", "CHI", season=2026, venue="PSD Bank Dome", tz="Europe/Berlin")
    mem.game(3, "2026-12-20 18:00", "CHI", "OTT", season=2026, venue="PSD Bank Dome", tz="Europe/Berlin")
    rows = mem.rows("team_schedule", "OTT", "travel_km, tz_shift, road_trip_game")
    assert rows[1][0] == pytest.approx(5900, abs=200)
    assert [r[1:] for r in rows] == [(0, 0), (6, 1), (0, 2)] and rows[2][0] == 0


def test_moved_teams(mem):
    mem.game(1, "2011-04-08 23:00", "ATL", "NYR", season=2010)
    mem.game(2, "2011-10-09 22:00", "WPG", "MTL", season=2011)
    mem.game(3, "2016-10-20 23:00", "NYI", "WPG", season=2016)
    assert mem.rows("team_schedule", "ATL", "franchise, travel_km") == [("WPG", 0)]
    assert mem.rows("team_schedule", "WPG", "travel_km")[0] == (0,)
    assert mem.rows("team_starter", "WPG", "backup")[0] == (False,)   # Atlanta's goalie counts as Winnipeg's No. 1
    mem.game(4, "2016-10-22 23:00", "NYI", "WPG", season=2016)
    assert mem.rows("team_schedule", "NYI", "travel_km") == [(0,), (0,)]


def test_playoffs_do_not_count_as_schedule(mem):
    mem.game(1, "2024-10-11 00:00", "MIN", "DAL")
    mem.game(2, "2024-10-12 00:00", "MIN", "DAL", game_type=3)
    assert len(mem.rows("team_schedule", "MIN", "rest_days")) == 1


def test_backup_and_played_yesterday(mem):
    for gid, (day, goalie) in enumerate([(11, 1), (13, 1), (15, 1), (16, 2), (17, 2)], 1):
        mem.game(gid, f"2024-10-{day} 00:00", "MIN", "DAL", goalies=(goalie, 50 + gid))
    rows = mem.rows("team_starter", "MIN", "backup, goalie_played_yesterday")
    assert rows == [(None, False), (False, False), (False, False), (True, False), (True, True)]


def test_goalie_quality_uses_earlier_games_and_the_league(mem):
    mem.game(1, "2024-10-11 00:00", "MIN", "DAL", goalies=(1, 2), score=(1, 1 + 4))
    mem.shots(1, 1, 50, 0.1, is_home=False)               # goalie 1: 5.0 expected, 5 allowed
    mem.shots(1, 2, 50, 0.1, first=100)                   # goalie 2: 5.0 expected, 1 allowed
    mem.game(2, "2024-10-13 00:00", "MIN", "DAL", goalies=(1, 2))
    mem.shots(2, 1, 50, 0.9, is_home=False)
    first, second = mem.rows("goalie_quality", "DAL", "goalie_shots, goalie_gsax100")
    assert first == (0, 0)
    league = 4 / 100
    assert second == (50, pytest.approx(100 * (4 - 50 * league) / 1050))


def test_elo():
    def expected(diff):
        return 1 / (1 + 10 ** (-diff / 400))

    games = [(1, 2024, "MIN", "DAL", 1, True), (2, 2024, "DAL", "MIN", -4, True), (3, 2025, "MIN", "DAL", 1, False)]
    out = rate(games)
    d1 = 6 * 0.8048 * (1 - expected(50))
    assert out[0] == (1, 1500, 1500)
    assert out[1] == (2, pytest.approx(1500 - d1), pytest.approx(1500 + d1))
    d2 = 6 * (0.6686 * math.log(4) + 0.8048) * (0 - expected(50 - 2 * d1))
    assert out[2][2] == pytest.approx(1500 + (-d1 + d2) * 2 / 3)


def test_elo_follows_moved_teams(mem):
    mem.game(1, "2024-04-10 02:00", "ARI", "EDM", season=2023, score=(9, 0))
    mem.game(2, "2024-10-09 02:00", "UTA", "CHI", season=2024)
    import db
    db.features(mem.con)
    [(home, away)] = mem.con.execute("SELECT home_elo, away_elo FROM elo WHERE game_id = 2").fetchall()
    assert home > 1500 and away == 1500
