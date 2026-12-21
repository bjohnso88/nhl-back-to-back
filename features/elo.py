"""Margin-of-victory Elo: each team's rating before every game, updated in start-time order."""
import math

K, HOME_EDGE, START = 6, 50, 1500  # common hockey settings, not fitted
SEASON_CARRY = 2 / 3               # the rest goes back to 1500 each new season


def rate(games):
    """games: (game_id, season, home, away, margin, true_home) in order. Returns (game_id, home_elo, away_elo)."""
    ratings, current, out = {}, None, []
    for game_id, season, home, away, margin, true_home in games:
        if season != current:
            ratings = {t: START + (r - START) * SEASON_CARRY for t, r in ratings.items()}
            current = season
        h, a = ratings.get(home, START), ratings.get(away, START)
        out.append((game_id, h, a))
        expected = 1 / (1 + 10 ** (-(h + HOME_EDGE * true_home - a) / 400))
        change = K * (0.6686 * math.log(abs(margin)) + 0.8048) * ((margin > 0) - expected)
        ratings[home], ratings[away] = h + change, a - change
    return out


def build(con):
    rows = rate(con.execute("""
        SELECT game_id, season, franchise(home), franchise(away), home_score - away_score,
               venue NOT IN (SELECT venue FROM neutral_venues)
                   AND NOT (season = 2019 AND game_type = 3)  -- playoff bubble
        FROM games ORDER BY start_time_utc, game_id""").fetchall())
    con.execute("CREATE OR REPLACE TABLE elo (game_id INTEGER PRIMARY KEY, home_elo DOUBLE, away_elo DOUBLE)")
    if rows:
        con.execute("INSERT INTO elo SELECT unnest(?), unnest(?), unnest(?)", [list(c) for c in zip(*rows)])
