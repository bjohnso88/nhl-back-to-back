-- The two tables every analysis script reads. Regular season from 2010-11 on.
-- Columns before the "results" line are known before puck drop.
CREATE OR REPLACE TABLE team_games AS
WITH periods AS (  -- 5v5 xG by period
    SELECT game_id, is_home, sum(xg) FILTER (period = 1) AS p1, sum(xg) FILTER (period = 3) AS p3
    FROM shots WHERE skaters_for = 5 AND skaters_against = 5 AND NOT empty_net GROUP BY ALL
),
t AS (
    SELECT s.game_id, s.season, s.game_date, s.start_time_utc, s.team, s.opponent, s.is_home,
           s.rest_days, s.back_to_back, s.three_in_four, s.four_in_six, s.travel_km, s.tz_shift,
           s.road_trip_game, s.local_hour, s.body_clock_hour,
           r.goalie_id, r.goalie, r.backup, r.goalie_played_yesterday, q.goalie_shots, q.goalie_saved, q.goalie_gsax100,
           CASE WHEN s.is_home THEN e.home_elo ELSE e.away_elo END AS elo,
           -- results
           g.end_type,
           CASE WHEN s.is_home THEN g.home_score ELSE g.away_score END AS goals_for,
           CASE WHEN s.is_home THEN g.away_score ELSE g.home_score END AS goals_against,
           CASE WHEN s.is_home THEN x.home_xg ELSE x.away_xg END AS xg_for,
           CASE WHEN s.is_home THEN x.away_xg ELSE x.home_xg END AS xg_against,
           CASE WHEN s.is_home THEN x.home_xg_5v5 ELSE x.away_xg_5v5 END AS xg_for_5v5,
           CASE WHEN s.is_home THEN x.away_xg_5v5 ELSE x.home_xg_5v5 END AS xg_against_5v5,
           CASE WHEN coalesce(pf.game_id, pa.game_id) IS NOT NULL THEN coalesce(pf.p1, 0) END AS xg_for_5v5_p1,
           CASE WHEN coalesce(pf.game_id, pa.game_id) IS NOT NULL THEN coalesce(pa.p1, 0) END AS xg_against_5v5_p1,
           CASE WHEN coalesce(pf.game_id, pa.game_id) IS NOT NULL THEN coalesce(pf.p3, 0) END AS xg_for_5v5_p3,
           CASE WHEN coalesce(pf.game_id, pa.game_id) IS NOT NULL THEN coalesce(pa.p3, 0) END AS xg_against_5v5_p3,
           CASE WHEN s.is_home THEN x.home_penalties ELSE x.away_penalties END AS penalties_taken,
           CASE WHEN s.is_home THEN x.away_penalties ELSE x.home_penalties END AS penalties_drawn
    FROM team_schedule s
    JOIN games g USING (game_id)
    JOIN elo e USING (game_id)
    JOIN team_starter r USING (game_id, team)
    LEFT JOIN goalie_quality q USING (game_id, team)
    LEFT JOIN team_xg x USING (game_id)
    LEFT JOIN periods pf ON pf.game_id = s.game_id AND pf.is_home = s.is_home
    LEFT JOIN periods pa ON pa.game_id = s.game_id AND pa.is_home <> s.is_home
    WHERE s.season >= 2010
)
SELECT *, goals_for > goals_against AS win FROM t ORDER BY start_time_utc, game_id, is_home DESC;

-- One row per game: h_ columns are the home team's, a_ columns the visitor's.
CREATE OR REPLACE TABLE games_wide AS
WITH side AS (SELECT * EXCLUDE (season, game_date, start_time_utc, end_type, opponent) FROM team_games)
SELECT g.season, g.game_date, g.start_time_utc, g.end_type, g.game_id,
       COLUMNS(h.* EXCLUDE (game_id, is_home)) AS "h_\0", COLUMNS(a.* EXCLUDE (game_id, is_home)) AS "a_\0"
FROM games g JOIN side h ON h.game_id = g.game_id AND h.is_home JOIN side a ON a.game_id = g.game_id AND NOT a.is_home
ORDER BY g.start_time_utc, g.game_id;
