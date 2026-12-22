"""NHL API: schedule, scores and starting goalies."""
import json
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from ingest.fetch import cached, get

API = "https://api-web.nhle.com/v1"


def parse_game(g):
    """One schedule entry as a games row."""
    start = datetime.fromisoformat(g["startTimeUTC"])
    return (g["id"], g["season"] // 10000, g["gameType"],
            start.astimezone(ZoneInfo(g["venueTimezone"])).date(), start.astimezone(timezone.utc).replace(tzinfo=None),
            g["venue"]["default"], g["venueTimezone"], g["homeTeam"]["abbrev"], g["awayTeam"]["abbrev"],
            g["homeTeam"]["score"], g["awayTeam"]["score"], g["gameOutcome"]["lastPeriodType"])


def schedule(season):
    """Final regular season and playoff games for a season start year, as the API gives them."""
    games, day = {}, f"{season}-09-15"
    while day and day <= date.today().isoformat():
        week = json.loads(get(f"{API}/schedule/{day}"))
        found = [g for d in week["gameWeek"] for g in d["games"]]
        if found and all(g["season"] // 10000 > season for g in found):
            break
        for g in found:
            if g["season"] // 10000 == season and g["gameType"] in (2, 3) and g["gameState"] == "OFF":
                games[g["id"]] = g
        day = week.get("nextStartDate")
    return list(games.values())


def boxscore(game_id):
    return json.loads(cached(f"boxscore/{str(game_id)[:4]}/{game_id}.json", f"{API}/gamecenter/{game_id}/boxscore"))


def parse_goalies(box):
    """The goalies table rows for one boxscore."""
    rows = []
    for side in ("homeTeam", "awayTeam"):
        for p in box["playerByGameStats"][side]["goalies"]:
            minutes, seconds = p.get("toi", "00:00").split(":")  # 2008-09 leaves it out for backups who sat
            rows.append((box["id"], box[side]["abbrev"], p["playerId"], p["name"]["default"], p.get("starter", False),
                         int(minutes) * 60 + int(seconds), p.get("goalsAgainst", 0)))
    return rows
