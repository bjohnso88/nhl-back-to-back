-- The starting goalie: who he is, how tired he is, and how good he has been. Earlier games only.
CREATE OR REPLACE TABLE team_starter AS
WITH s AS (
    SELECT t.game_id, t.team, t.game_date, t.start_time_utc, g.goalie_id, g.name,
           list(g.goalie_id) OVER (PARTITION BY t.franchise ORDER BY t.start_time_utc
                                   ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING) AS prev
    FROM team_schedule t LEFT JOIN goalies g ON g.game_id = t.game_id AND g.team = t.team AND g.starter
),
no1 AS (  -- most starts in the previous 20 games; a tie goes to the more recent starter
    SELECT game_id, team, arg_max(goalie, starts * 100 + last) AS no1
    FROM (SELECT game_id, team, goalie, count(*) AS starts, max(pos) AS last
          FROM (SELECT game_id, team, unnest(prev) AS goalie, generate_subscripts(prev, 1) AS pos FROM s)
          WHERE goalie IS NOT NULL GROUP BY ALL)
    GROUP BY ALL
),
played AS (
    SELECT DISTINCT goalie_id, game_date FROM goalies JOIN games USING (game_id) WHERE toi_sec > 0
)
SELECT s.game_id, s.team, s.goalie_id, s.name AS goalie, s.goalie_id <> no1.no1 AS backup,
       CASE WHEN s.goalie_id IS NOT NULL THEN p.goalie_id IS NOT NULL END AS goalie_played_yesterday
FROM s
LEFT JOIN no1 USING (game_id, team)
LEFT JOIN played p ON p.goalie_id = s.goalie_id AND p.game_date = s.game_date - 1;

-- Goals saved above expected over his previous 60 games, per 100 unblocked shots, shrunk toward the league average.
-- Each game is measured against the league over the year up to that day, because MoneyPuck's xG runs a few percent
-- high or low in different seasons. Goals come from the boxscore: MoneyPuck misses some empty-net flags.
-- The 3400 shots of shrinkage are fitted on the 2008-09 and 2009-10 warm-up seasons (analysis/shrinkage.py).
CREATE OR REPLACE TABLE goalie_quality AS
WITH gg AS (
    SELECT g.game_id, g.goalie_id, m.game_date, m.start_time_utc, s.shots, s.xg - g.goals_against AS saved
    FROM goalies g JOIN games m USING (game_id)
    JOIN (SELECT game_id, goalie_id, count(*) AS shots, sum(xg) AS xg
          FROM shots WHERE NOT empty_net AND goalie_id IS NOT NULL GROUP BY ALL) s USING (game_id, goalie_id)
),
days AS (
    SELECT game_date, sum(sum(saved)) OVER w / sum(sum(shots)) OVER w AS league
    FROM gg GROUP BY game_date
    WINDOW w AS (ORDER BY game_date RANGE BETWEEN INTERVAL 365 DAY PRECEDING AND CURRENT ROW)
),
form AS (
    SELECT goalie_id, start_time_utc, sum(shots) OVER w AS shots, sum(saved - shots * league) OVER w AS saved
    FROM gg JOIN days USING (game_date)
    WINDOW w AS (PARTITION BY goalie_id ORDER BY start_time_utc ROWS BETWEEN 59 PRECEDING AND CURRENT ROW)
)
SELECT t.game_id, t.team, coalesce(f.shots, 0) AS goalie_shots, coalesce(f.saved, 0) AS goalie_saved,
       100 * coalesce(f.saved, 0) / (coalesce(f.shots, 0) + 3400) AS goalie_gsax100
FROM (SELECT x.*, s.start_time_utc FROM team_starter x JOIN team_schedule s USING (game_id, team)
      WHERE x.goalie_id IS NOT NULL) t
ASOF LEFT JOIN form f ON f.goalie_id = t.goalie_id AND t.start_time_utc > f.start_time_utc;
