from pathlib import Path

import duckdb

from features import elo

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "data" / "nhl.duckdb"


def connect(read_only=True):
    if not read_only:
        DB_PATH.parent.mkdir(exist_ok=True)
    return duckdb.connect(str(DB_PATH), read_only=read_only)


def create(con):
    """Create missing tables and reload the venue files."""
    con.execute((ROOT / "schema.sql").read_text())
    for table in ("arenas", "neutral_venues"):
        con.execute(f"DELETE FROM {table}")
        con.execute(f"INSERT INTO {table} SELECT * FROM read_csv(?)", [str(ROOT / "ingest" / f"{table}.csv")])


def features(con):
    """Rebuild every pregame feature from the raw tables."""
    for name in ("schedule", "goalie"):
        con.execute((ROOT / "features" / f"{name}.sql").read_text())
    elo.build(con)
    con.execute((ROOT / "features" / "tables.sql").read_text())
