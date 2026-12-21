"""MoneyPuck shot files (credit: MoneyPuck.com, free for non-commercial use)."""
import io
import tempfile
import zipfile
from pathlib import Path

URL = "https://peter-tanner.com/moneypuck/downloads/shots_{}.zip"  # linked from moneypuck.com/data.htm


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
                SELECT ? * 1000000 + game_id::INT, id::INT, ?, period::INT, home,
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
