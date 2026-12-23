import json
import csv
from pathlib import Path

MATCH_DIR = Path("data/raw/all_matches")
OUTPUT_DIR = Path("data/processed")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

match_files = sorted(MATCH_DIR.glob("*.json"))

players = {}
matches = []
match_players = []

for file_path in match_files:

    with file_path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    info = data.get("info", {})
    match_id = file_path.stem

    registry = info.get("registry", {}) or {}
    people = registry.get("people", {}) or {}
    venues = registry.get("venues", {}) or {}

    venue = info.get("venue", "") or ""
    outcome = info.get("outcome", {}) or {}
    event = info.get("event", {}) or {}

    if isinstance(event, dict):
        event_name = event.get("name", "")
    else:
        event_name = str(event)

    teams = info.get("teams", []) or []
    dates = info.get("dates", []) or []

    matches.append({
        "match_id": match_id,
        "date": dates[0] if dates else "",
        "venue": venue,
        "venue_id": venues.get(venue, ""),
        "city": info.get("city", ""),
        "match_type": info.get("match_type", ""),
        "gender": info.get("gender", ""),
        "season": info.get("season", ""),
        "event": event_name,
        "teams": " | ".join(teams),
        "winner": outcome.get("winner", "")
    })

    for team, team_players in (info.get("players", {}) or {}).items():

        for player_name in team_players:

            player_id = people.get(player_name, "")
            player_key = player_id or player_name.strip().casefold()

            if player_key not in players:
                players[player_key] = {
                    "player_id": player_id,
                    "player_name": player_name
                }

            match_players.append({
                "match_id": match_id,
                "player_id": player_id,
                "player_name": player_name,
                "team": team
            })


def save_csv(filename, columns, rows):

    file_path = OUTPUT_DIR / filename

    with file_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    print("Created:", file_path)


save_csv(
    "players.csv",
    ["player_id", "player_name"],
    sorted(players.values(), key=lambda x: x["player_name"].casefold())
)

save_csv(
    "matches.csv",
    [
        "match_id", "date", "venue", "venue_id", "city",
        "match_type", "gender", "season", "event", "teams", "winner"
    ],
    matches
)

save_csv(
    "match_players.csv",
    ["match_id", "player_id", "player_name", "team"],
    match_players
)

print("\nPIPELINE EXTRACTION COMPLETED")
print("Total matches:", len(matches))
print("Unique players:", len(players))
print("Player match appearances:", len(match_players))