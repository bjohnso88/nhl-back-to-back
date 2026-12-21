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

-- Goals saved above expected over his previous 60 games, per 100 unblocked shots, compared with the league's
-- previous year and shrunk toward it. Goals come from the boxscore because MoneyPuck misses some empty-net flags.
-- shortcut: 1000 shots of shrinkage is a starting guess; Step 1 fits it on the 2008-09 and 2009-10 warm-up seasons.
CREATE OR REPLACE TABLE goalie_quality AS
WITH gg AS (
    SELECT g.game_id, g.goalie_id, m.game_date, m.start_time_utc, s.shots, s.xg - g.goals_against AS saved
    FROM goalies g JOIN games m USING (game_id)
    JOIN (SELECT game_id, goalie_id, count(*) AS shots, sum(xg) AS xg
          FROM shots WHERE NOT empty_net AND goalie_id IS NOT NULL GROUP BY ALL) s USING (game_id, goalie_id)
),
days AS (
    SELECT d.game_date, coalesce(sum(gg.saved) / sum(gg.shots), 0) AS league
    FROM (SELECT DISTINCT game_date FROM games) d
    LEFT JOIN gg ON gg.game_date BETWEEN d.game_date - 365 AND d.game_date - 1
    GROUP BY d.game_date
),
form AS (
    SELECT goalie_id, start_time_utc, sum(shots) OVER w AS shots, sum(saved) OVER w AS saved
    FROM gg WINDOW w AS (PARTITION BY goalie_id ORDER BY start_time_utc ROWS BETWEEN 59 PRECEDING AND CURRENT ROW)
)
SELECT t.game_id, t.team, coalesce(f.shots, 0) AS goalie_shots,
       coalesce(100 * (f.saved - f.shots * d.league) / (f.shots + 1000), 0) AS goalie_gsax100
FROM (SELECT x.*, s.start_time_utc, s.game_date FROM team_starter x JOIN team_schedule s USING (game_id, team)
      WHERE x.goalie_id IS NOT NULL) t
JOIN days d USING (game_date)
ASOF LEFT JOIN form f ON f.goalie_id = t.goalie_id AND t.start_time_utc > f.start_time_utc;
