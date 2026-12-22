"""MoneyPuck shot files (credit: MoneyPuck.com, free for non-commercial use)."""
import io
import tempfile
import zipfile
from pathlib import Path

URL = "https://peter-tanner.com/moneypuck/downloads/shots_{}.zip"  # both linked from moneypuck.com/data.htm
TEAM_URL = "https://moneypuck.com/moneypuck/playerData/careers/gameByGame/all_teams.csv"


def load_shots(con, season, archive):
    """Replace one season's shots from the bytes of its zip file."""
    with zipfile.ZipFile(io.BytesIO(archive)) as z, tempfile.TemporaryDirectory() as tmp:
        csv = Path(tmp) / "shots.csv"
        csv.write_bytes(z.read(f"shots_{season}.csv"))
        con.begin()
        try:
            con.execute("DELETE FROM shots WHERE season = ?", [season])
            con.execute("""
                INSERT INTO shots
                SELECT DISTINCT ON (game_id::INT, id::INT)  -- a few older games are in the file twice
                       ? * 1000000 + game_id::INT, id::INT, ?, period::INT, home,
                       CASE WHEN NOT empty THEN nullif(goalieIdForShot::DOUBLE::INT, 0) END,
                       event = 'GOAL', xGoal::DOUBLE,
                       CASE WHEN home THEN homeSkatersOnIce ELSE awaySkatersOnIce END::INT,
                       CASE WHEN home THEN awaySkatersOnIce ELSE homeSkatersOnIce END::INT,
                       CASE WHEN home THEN 1 ELSE -1 END * (homeTeamGoals::INT - awayTeamGoals::INT), empty
                FROM (SELECT *, isHomeTeam::DOUBLE = 1 AS home, shotOnEmptyNet::DOUBLE = 1 AS empty
                      FROM read_csv(?, all_varchar = true))
            """, [season, season, str(csv)])
            con.commit()
        except BaseException:
            con.rollback()
            raise


def load_teams(con, csv):
    """Replace the team-game totals from MoneyPuck's all-seasons file."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "teams.csv"
        path.write_bytes(csv)
        con.execute("DELETE FROM team_xg")
        con.execute("""
            INSERT INTO team_xg
            SELECT a.gameId, a.xGoalsFor, a.xGoalsAgainst, e.xGoalsFor, e.xGoalsAgainst, a.penaltiesFor, a.penaltiesAgainst
            FROM read_csv($path) a JOIN read_csv($path) e USING (gameId, team)
            WHERE a.situation = 'all' AND e.situation = '5on5'
              -- Arizona's 2011-14 home games mark both teams AWAY and list Arizona as its own opponent
              AND (a.home_or_away = 'HOME' OR a.opposingTeam = team)
              AND a.gameId IN (SELECT game_id FROM games)""", {"path": str(path)})
