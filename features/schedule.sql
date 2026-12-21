-- Rest, travel and body clock for each team, all known before puck drop. Regular season only; restarts each season.
CREATE OR REPLACE MACRO km(lat1, lon1, lat2, lon2) AS
    2 * 6371 * asin(sqrt(pow(sin(radians(lat2 - lat1) / 2), 2)
        + cos(radians(lat1)) * cos(radians(lat2)) * pow(sin(radians(lon2 - lon1) / 2), 2)));
-- Wall-clock time in zone tz for a UTC timestamp, whatever the session time zone is.
CREATE OR REPLACE MACRO local_time(tz, utc) AS timezone(tz, timezone('UTC', utc));
CREATE OR REPLACE MACRO utc_offset(tz, utc) AS date_diff('minute', utc, local_time(tz, utc)) / 60;
-- Rosters that moved city keep their history.
CREATE OR REPLACE MACRO franchise(team) AS
    CASE WHEN team = 'ATL' THEN 'WPG' WHEN team IN ('PHX', 'ARI') THEN 'UTA' ELSE team END;

CREATE OR REPLACE TABLE team_schedule AS
WITH g AS (
    SELECT g.*, coalesce(n.lat, h.lat) AS vlat, coalesce(n.lon, h.lon) AS vlon, n.venue IS NOT NULL AS far_site
    FROM games g
    JOIN arenas h ON h.team = g.home AND g.season BETWEEN h.first_season AND h.last_season
    LEFT JOIN neutral_venues n ON n.venue = g.venue
    WHERE g.game_type = 2
),
tg AS (
    SELECT * EXCLUDE (home, away, home_score, away_score), home AS team, away AS opponent, TRUE AS is_home FROM g
    UNION ALL
    SELECT * EXCLUDE (home, away, home_score, away_score), away, home, FALSE FROM g
),
s AS (
    SELECT tg.*, t.tz AS home_tz, franchise(tg.team) AS franchise,
           NOT is_home OR far_site AS on_road,
           game_date - lag(game_date) OVER w - 1 AS rest_days,            -- 0 = played yesterday, NULL = season opener
           count(*) OVER (PARTITION BY season, tg.team ORDER BY game_date
                          RANGE BETWEEN INTERVAL 3 DAY PRECEDING AND CURRENT ROW) >= 3 AS three_in_four,
           count(*) OVER (PARTITION BY season, tg.team ORDER BY game_date
                          RANGE BETWEEN INTERVAL 5 DAY PRECEDING AND CURRENT ROW) >= 4 AS four_in_six,
           coalesce(lag(vlat) OVER w, t.lat) AS plat,                     -- season opener: from home
           coalesce(lag(vlon) OVER w, t.lon) AS plon,
           coalesce(lag(venue_tz) OVER w, t.tz) AS ptz
    FROM tg JOIN arenas t ON t.team = tg.team AND tg.season BETWEEN t.first_season AND t.last_season
    WINDOW w AS (PARTITION BY season, tg.team ORDER BY start_time_utc)
),
runs AS (
    SELECT *, row_number() OVER (PARTITION BY season, team ORDER BY start_time_utc)
              - row_number() OVER (PARTITION BY season, team, on_road ORDER BY start_time_utc) AS run
    FROM s
)
SELECT game_id, season, game_date, start_time_utc, team, opponent, franchise, is_home,
       rest_days, coalesce(rest_days = 0, FALSE) AS back_to_back, three_in_four, four_in_six,
       -- shortcut: assumes a direct trip from the last venue; test a "went home first" version in Step 2
       km(plat, plon, vlat, vlon) AS travel_km,
       utc_offset(venue_tz, start_time_utc) - utc_offset(ptz, start_time_utc) AS tz_shift,  -- positive = east
       CASE WHEN on_road THEN row_number() OVER (PARTITION BY season, team, on_road, run ORDER BY start_time_utc)
            ELSE 0 END AS road_trip_game,
       date_part('hour', local_time(venue_tz, start_time_utc)) + date_part('minute', local_time(venue_tz, start_time_utc)) / 60 AS local_hour,
       date_part('hour', local_time(home_tz, start_time_utc)) + date_part('minute', local_time(home_tz, start_time_utc)) / 60 AS body_clock_hour
FROM runs;
