import json
from pathlib import Path

MATCH_DIR = Path("data/raw/matches")

files = sorted(MATCH_DIR.glob("*.json"))

if not files:
    print("No match files found. Run download_data.py first.")
    exit()

match_file = files[0]

with match_file.open("r", encoding="utf-8") as file:
    match = json.load(file)

info = match.get("info", {})

print("\nMATCH FILE:", match_file.name)
print("DATA VERSION:", match.get("meta", {}).get("data_version"))
print("VENUE:", info.get("venue"))
print("CITY:", info.get("city"))
print("DATE:", info.get("dates"))
print("MATCH TYPE:", info.get("match_type"))
print("TEAMS:", info.get("teams"))

print("\nPLAYERS:")

for team, players in info.get("players", {}).items():
    print("\nTEAM:", team)

    for player in players:
        print("-", player)

print("\nTOP LEVEL SECTIONS:", list(match.keys()))