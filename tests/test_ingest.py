import io
import zipfile

from ingest import moneypuck, nhl


def test_parse_schedule_uses_the_local_date():
    row = nhl.parse_game({
        "id": 2010020500, "season": 20102011, "gameType": 2, "startTimeUTC": "2010-12-22T03:30:00Z",
        "venueTimezone": "America/Los_Angeles", "venue": {"default": "STAPLES Center"},
        "homeTeam": {"abbrev": "LAK", "score": 5}, "awayTeam": {"abbrev": "COL", "score": 0},
        "gameOutcome": {"lastPeriodType": "REG"}})
    assert row[:2] == (2010020500, 2010) and str(row[3]) == "2010-12-21" and str(row[4]) == "2010-12-22 03:30:00"


def test_parse_goalies():
    box = {"id": 1, "homeTeam": {"abbrev": "TOR"}, "awayTeam": {"abbrev": "MTL"}, "playerByGameStats": {
        "homeTeam": {"goalies": [{"playerId": 7, "name": {"default": "A"}, "toi": "58:49", "starter": True, "goalsAgainst": 2}]},
        "awayTeam": {"goalies": [{"playerId": 8, "name": {"default": "B"}, "toi": "00:00", "starter": False}]}}}
    assert nhl.parse_goalies(box) == [(1, "TOR", 7, "A", True, 3529, 2), (1, "MTL", 8, "B", False, 0, 0)]


def test_load_shots(mem):
    header = ("game_id,id,period,isHomeTeam,shotOnEmptyNet,goalieIdForShot,event,xGoal,"
              "homeSkatersOnIce,awaySkatersOnIce,homeTeamGoals,awayTeamGoals\n")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("shots_2010.csv", header + "20001,5,1,0.0,0,8471679.0,GOAL,0.2,5,4,1,3\n20001,9,3,1.0,1,0,MISS,0.5,6,5,1,4\n")
    for _ in range(2):                                    # reloading replaces, never duplicates
        moneypuck.load_shots(mem.con, 2010, buf.getvalue())
    assert mem.con.execute("SELECT * FROM shots ORDER BY event_id").fetchall() == [
        (2010020001, 5, 2010, 1, False, 8471679, True, 0.2, 4, 5, 2, False),
        (2010020001, 9, 2010, 3, True, None, False, 0.5, 6, 5, -3, True)]
