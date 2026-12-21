"""Download everything once, then build data/nhl.duckdb: uv run python -m ingest.run [--update]

Raw files are kept in data/raw and reused, so a rebuild gives the same database. --update refetches the current season.
"""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

import db
from ingest import moneypuck, nhl
from ingest.fetch import RAW, cached

FIRST = 2008  # 2008-09 and 2009-10 only warm up Elo and goalie ratings
LAST = date.today().year - (date.today().month < 9)
SEASONS = range(FIRST, LAST + 1)


def raw_schedule(season):
    path = RAW / "schedule" / f"{season}.json"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(nhl.schedule(season)))
    return [nhl.parse_game(g) for g in json.loads(path.read_text())]


def files():
    """MoneyPuck downloads as {cache path: url}."""
    return {"moneypuck/all_teams.csv": moneypuck.TEAM_URL,
            **{f"moneypuck/shots_{s}.zip": moneypuck.URL.format(s) for s in SEASONS}}


def regular(games):
    return [g[0] for g in games if g[2] == 2]


def download():
    """Fetch whatever is missing. Three requests at a time, to be polite."""
    failed = []
    with ThreadPoolExecutor(3) as pool:
        games = [g for season in pool.map(raw_schedule, SEASONS) for g in season]
        print(f"{len(games)} games on the schedule", flush=True)
        jobs = {pool.submit(cached, path, url): path for path, url in files().items()}
        jobs |= {pool.submit(nhl.boxscore, gid): gid for gid in regular(games)}
        for i, job in enumerate(as_completed(jobs), 1):
            if job.exception():
                failed.append(jobs[job])
                print(f"  {jobs[job]} failed: {job.exception()!r}", flush=True)
            if i % 1000 == 0:
                print(f"  {i}/{len(jobs)}", flush=True)
    return games, failed


def insert(con, table, rows):
    con.execute(f"INSERT INTO {table} SELECT {', '.join(['unnest(?)'] * len(rows[0]))}", [list(c) for c in zip(*rows)])


def check_venues(con):
    """A game in another time zone than the home arena needs coordinates, or its travel would be wrong."""
    missing = con.execute("""
        SELECT DISTINCT venue, venue_tz FROM games g
        JOIN arenas a ON a.team = g.home AND g.season BETWEEN a.first_season AND a.last_season
        WHERE game_type = 2 AND venue NOT IN (SELECT venue FROM neutral_venues)
          AND utc_offset(venue_tz, start_time_utc) <> utc_offset(tz, start_time_utc)""").fetchall()
    if missing:
        raise ValueError(f"add these to ingest/neutral_venues.csv: {missing}")


def build(con, games):
    db.create(con)
    for table in ("games", "goalies", "shots", "team_xg"):
        con.execute(f"DELETE FROM {table}")
    insert(con, "games", games)
    with ThreadPoolExecutor() as pool:
        boxes = pool.map(lambda gid: nhl.parse_goalies(nhl.boxscore(gid)), regular(games))
        insert(con, "goalies", [row for box in boxes for row in box])
    for season in SEASONS:
        moneypuck.load_shots(con, season, cached(f"moneypuck/shots_{season}.zip", moneypuck.URL.format(season)))
    moneypuck.load_teams(con, cached("moneypuck/all_teams.csv", moneypuck.TEAM_URL))
    db.features(con)
    check_venues(con)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--update", action="store_true", help="refetch the current season")
    if ap.parse_args().update:
        for path in (f"schedule/{LAST}.json", f"moneypuck/shots_{LAST}.zip.gz", "moneypuck/all_teams.csv.gz"):
            (RAW / path).unlink(missing_ok=True)
    games, failed = download()
    if failed:
        sys.exit(f"{len(failed)} downloads failed; run again to retry them")
    with db.connect(read_only=False) as con:
        build(con, games)
    print("built", db.DB_PATH.relative_to(db.ROOT))


if __name__ == "__main__":
    main()
