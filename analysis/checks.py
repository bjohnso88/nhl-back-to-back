"""Data checks on the built database: uv run python -m analysis.checks

Prints a season-by-season table and stops with an error if anything that must hold does not.
"""
import db

OFFICIAL = {2012: 720, 2017: 1271, 2018: 1271, 2019: 1082, 2020: 868} | dict.fromkeys(range(2021, 2026), 1312)

# Each query must return no rows.
MUST_BE_EMPTY = {
    "team-games without exactly one starter": """
        SELECT game_id, team FROM team_schedule LEFT JOIN goalies USING (game_id, team)
        GROUP BY ALL HAVING count(*) FILTER (starter) <> 1""",
    "goalie rows whose team is not in the game": """
        SELECT game_id, team FROM goalies JOIN games USING (game_id) WHERE team NOT IN (home, away)""",
    "goalies who faced 5 or more shots but have no ice time": """
        SELECT game_id, goalie_id FROM goalies JOIN shots USING (game_id, goalie_id)
        WHERE toi_sec = 0 GROUP BY ALL HAVING count(*) >= 5""",
    "teams playing twice in a day": """
        SELECT team, game_date FROM team_schedule GROUP BY ALL HAVING count(*) > 1""",
    "back-to-backs that need impossible travel (over 6000 km)": """
        SELECT game_id, team FROM team_schedule WHERE back_to_back AND travel_km > 6000""",
    "starts outside 9 a.m. to 11 p.m. local time": """
        SELECT game_id, local_hour FROM team_schedule WHERE local_hour NOT BETWEEN 9 AND 23""",
    "games with period xG but no shots": """
        SELECT game_id FROM team_games WHERE xg_for_5v5_p1 IS NOT NULL AND game_id NOT IN (SELECT game_id FROM shots)""",
    "tied final scores": "SELECT game_id FROM games WHERE home_score = away_score",
    "shootouts and overtimes not decided by one goal": """
        SELECT game_id FROM games WHERE end_type <> 'REG' AND abs(home_score - away_score) <> 1""",
    "seasons where a team's game count is off by more than one": """
        SELECT season, team, count(*) AS n FROM team_games
        WHERE season < (SELECT max(season) FROM games) AND season <> 2019 GROUP BY season, team
        QUALIFY abs(n - median(n) OVER (PARTITION BY season)) > 1""",
}

BY_SEASON = """
WITH s AS (
    SELECT game_id, coalesce(sum(is_goal::INT) FILTER (is_home), 0) AS h, coalesce(sum(is_goal::INT) FILTER (NOT is_home), 0) AS a,
           sum(xg) FILTER (is_home) AS hx
    FROM shots GROUP BY 1
),
g AS (
    SELECT g.*, home_score - (end_type = 'SO' AND home_score > away_score)::INT AS hg,
           away_score - (end_type = 'SO' AND away_score > home_score)::INT AS ag
    FROM games g WHERE game_type = 2 AND season >= 2010
)
SELECT g.season, count(*) AS games, count(*) - count(s.game_id) AS no_shots, count(*) - count(x.game_id) AS no_xg,
       count(*) FILTER (s.h <> hg OR s.a <> ag) AS goals_differ,
       round(avg(abs(x.home_xg - s.hx)), 3) AS xg_file_gap,
       round(sum(x.home_xg + x.away_xg) / sum(hg + ag), 3) AS xg_per_goal,
       round(avg((home_score > away_score)::INT), 3) AS home_win, round(avg((end_type <> 'REG')::INT), 3) AS overtime,
       round(avg(t.b2b), 3) AS b2b, round(avg(t.backup), 3) AS backup, sum(t.no_backup_flag)::INT AS no_backup_flag,
       sum(t.both_nights)::INT AS same_goalie_b2b, sum(t.n_b2b)::INT AS n_b2b
FROM g LEFT JOIN s USING (game_id) LEFT JOIN team_xg x USING (game_id)
JOIN (SELECT game_id, avg(back_to_back::INT) AS b2b, avg(backup::INT) AS backup, sum((backup IS NULL)::INT) AS no_backup_flag,
             sum((back_to_back AND goalie_played_yesterday)::INT) AS both_nights, sum(back_to_back::INT) AS n_b2b
      FROM team_games GROUP BY 1) t USING (game_id)
GROUP BY g.season ORDER BY g.season"""


def main():
    problems = []
    with db.connect() as con:
        print(con.execute(BY_SEASON).df().to_string(index=False))
        for name, sql in MUST_BE_EMPTY.items():
            rows = con.execute(sql).fetchall()
            print(f"{'ok  ' if not rows else 'FAIL'} no {name}" + (f": {len(rows)}, e.g. {rows[:5]}" if rows else ""))
            problems += [name] if rows else []
        counts = dict(con.execute("SELECT season, count(*) // 2 FROM team_games GROUP BY 1").fetchall())
        wrong = {s: n for s, n in counts.items() if s < max(counts) and n != OFFICIAL.get(s, 1230)}
        print(f"{'ok  ' if not wrong else 'FAIL'} official number of games every season {wrong or ''}")
        problems += ["game counts"] if wrong else []
    if problems:
        raise SystemExit(f"{len(problems)} checks failed")


if __name__ == "__main__":
    main()
