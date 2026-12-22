-- Teams are NHL abbreviations as used that season (PHX until 2013-14, then ARI).

-- Seasons are start years: 2010 means 2010-11.
CREATE TABLE IF NOT EXISTS arenas (
    team VARCHAR, first_season INTEGER, last_season INTEGER,
    city VARCHAR, lat DOUBLE, lon DOUBLE, tz VARCHAR
);

-- Games far from the home team's arena. All others use the home arena.
CREATE TABLE IF NOT EXISTS neutral_venues (venue VARCHAR PRIMARY KEY, city VARCHAR, lat DOUBLE, lon DOUBLE);

CREATE TABLE IF NOT EXISTS games (
    game_id INTEGER PRIMARY KEY,
    season INTEGER,                          -- start year
    game_type INTEGER,                       -- 2 regular season, 3 playoffs
    game_date DATE,                          -- local date at the venue
    start_time_utc TIMESTAMP,
    venue VARCHAR, venue_tz VARCHAR,
    home VARCHAR, away VARCHAR,
    home_score INTEGER, away_score INTEGER,  -- includes the shootout winner's extra goal
    end_type VARCHAR                         -- REG, OT, SO
);

-- Every goalie who dressed, from the official boxscore. Regular season only.
CREATE TABLE IF NOT EXISTS goalies (
    game_id INTEGER, team VARCHAR, goalie_id INTEGER, name VARCHAR, starter BOOLEAN,
    toi_sec INTEGER, goals_against INTEGER,  -- excludes empty-net goals
    PRIMARY KEY (game_id, goalie_id)
);

-- MoneyPuck unblocked shots: on goal, missed, and goals. No shootouts.
CREATE TABLE IF NOT EXISTS shots (
    game_id INTEGER, event_id INTEGER, season INTEGER, period INTEGER,
    is_home BOOLEAN,                         -- the shooting team is the home team
    goalie_id INTEGER,                       -- NULL when the net is empty
    is_goal BOOLEAN, xg DOUBLE,
    skaters_for INTEGER, skaters_against INTEGER,
    score_diff INTEGER,                      -- shooting team minus opponent, before the shot
    empty_net BOOLEAN,
    PRIMARY KEY (game_id, event_id)
);

-- MoneyPuck team totals per game, from the home team's row. The 5v5 figures leave out empty nets.
CREATE TABLE IF NOT EXISTS team_xg (
    game_id INTEGER PRIMARY KEY,
    home_xg DOUBLE, away_xg DOUBLE, home_xg_5v5 DOUBLE, away_xg_5v5 DOUBLE,
    home_penalties INTEGER, away_penalties INTEGER  -- penalties taken
);
