"""Sample sizes, how often backups start, and how goalie ratings behave: uv run python -m analysis.sample"""
import pandas as pd

import db
from analysis.shrinkage import estimate
from analysis.stats import save

SQL = """
WITH t AS (
    SELECT t.*, back_to_back AND goalie_id = lag(goalie_id) OVER (PARTITION BY season, team ORDER BY start_time_utc) AS same,
           CASE WHEN season < 2020 THEN '2010-11 to 2019-20' WHEN season = 2020 THEN '2020-21'
                WHEN season < 2026 THEN '2021-22 to 2025-26' ELSE '2026-27' END AS era
    FROM team_games t),
s AS (SELECT game_id, goalie_id, count(*) AS n, sum(xg) AS xg FROM shots WHERE NOT empty_net GROUP BY ALL),
r AS (  -- each start's goals saved above expected against that season's average, beside the rating he came in with
    SELECT t.goalie_shots < 2000 AS thin, t.goalie_gsax100 AS rating, s.n, s.xg - g.goals_against AS saved,
           sum(s.xg - g.goals_against) OVER y / sum(s.n) OVER y AS league
    FROM t JOIN s USING (game_id, goalie_id) JOIN goalies g USING (game_id, goalie_id) WINDOW y AS (PARTITION BY t.season))
SELECT 'games' AS what, 'all' AS "group", count(DISTINCT game_id) AS value FROM t
UNION ALL SELECT 'team-games on zero rest', 'all', count(*) FILTER (back_to_back) FROM t
UNION ALL SELECT 'team-games on zero rest', era, count(*) FILTER (back_to_back) FROM t GROUP BY era
UNION ALL SELECT 'zero-rest games on the road, percent', 'all', 100 * avg((NOT is_home)::INT) FROM t WHERE back_to_back
UNION ALL SELECT 'average miles traveled, 2013-14 to 2019-20', CASE WHEN is_home THEN 'home' ELSE 'road' END, avg(travel_km) / 1.609344 FROM t WHERE season BETWEEN 2013 AND 2019 GROUP BY is_home
UNION ALL SELECT 'same goalie started both nights', era, count(*) FILTER (same) FROM t GROUP BY era
UNION ALL SELECT 'same goalie started both nights, percent of back-to-backs', era, 100 * count(*) FILTER (same) / count(*) FROM t WHERE back_to_back GROUP BY era
UNION ALL SELECT 'backup started, percent', CASE WHEN back_to_back THEN 'zero rest' ELSE 'rested' END, 100 * avg(backup::INT) FROM t GROUP BY back_to_back
UNION ALL SELECT 'average goalie rating (goals per 100 shots)', CASE WHEN backup THEN 'backups' ELSE 'No. 1 goalies' END, avg(goalie_gsax100) FROM t WHERE backup IS NOT NULL GROUP BY backup
UNION ALL SELECT 'rated', CASE WHEN thin THEN 'under 2,000 shots of history' ELSE '2,000 shots or more' END, sum(rating * n) / sum(n) FROM r GROUP BY thin
UNION ALL SELECT 'actual', CASE WHEN thin THEN 'under 2,000 shots of history' ELSE '2,000 shots or more' END, 100 * sum(saved - n * league) / sum(n) FROM r GROUP BY thin
ORDER BY 1, 2"""


def main():
    with db.connect() as con:
        rows = con.execute(SQL).df().to_dict("records")
        for label, first, last in (("2008-09 to 2009-10", 2008, 2009), ("2010-11 to 2025-26", 2010, 2025)):
            n, k, lo, hi = estimate(con, first, last)
            rows.append({"what": "goalie shrinkage, shots", "group": label, "value": k, "lo": lo, "hi": hi, "goalies": n})
    save("sample", rows)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    print(main().round(3).to_string(index=False))
