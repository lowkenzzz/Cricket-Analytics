
import csv
from pathlib import Path
from collections import defaultdict

DATA_DIR = Path("data/processed")

VENUE_INNINGS_FILE = DATA_DIR / "venue_innings.csv"
BATTING_FILE = DATA_DIR / "player_batting_innings.csv"
BOWLING_FILE = DATA_DIR / "player_bowling_innings.csv"

OUTPUT_DIR = Path("outputs")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

required_files = [
    VENUE_INNINGS_FILE,
    BATTING_FILE,
    BOWLING_FILE
]

for path in required_files:
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Run the previous pipeline steps first."
        )


def number(value):
    try:
        return int(value)
    except (ValueError, TypeError):
        return 0


def get_sample_size(matches):

    if matches < 5:
        return "low"

    if matches < 20:
        return "medium"

    return "larger"


def get_player_key(player_id, player_name):

    if player_id:
        return "id:" + player_id

    return "name:" + " ".join(player_name.casefold().split())


def get_venue_key(venue_id, venue_name):

    if venue_id:
        return "id:" + venue_id

    return "name:" + " ".join(venue_name.casefold().split())


# Get the venue ID and balls per over for each match
venue_by_match = {}

with VENUE_INNINGS_FILE.open("r", newline="", encoding="utf-8") as file:

    reader = csv.DictReader(file)

    for row in reader:

        match_id = row["match_id"]

        if match_id not in venue_by_match:

            venue_name = row.get("venue", "")
            venue_id = row.get("venue_id", "")

            venue_by_match[match_id] = {
                "venue": venue_name,
                "venue_id": venue_id,
                "venue_key": row.get("venue_key") or get_venue_key(
                    venue_id, venue_name
                ),
                "city": row.get("city", ""),
                "balls_per_over": number(
                    row.get("balls_per_over")
                ) or 6
            }


# Calculate player batting statistics at each venue
batting_groups = defaultdict(lambda: {
    "player_id": "",
    "player_name": "",
    "venue_id": "",
    "venue_key": "",
    "venue": "",
    "city": "",
    "match_type": "",
    "gender": "",
    "matches": set(),
    "innings": 0,
    "runs": 0,
    "balls_faced": 0,
    "fours": 0,
    "sixes": 0,
    "dismissals": 0,
    "not_outs": 0,
    "highest_score": 0,
    "highest_score_not_out": 0
})

with BATTING_FILE.open("r", newline="", encoding="utf-8") as file:

    reader = csv.DictReader(file)

    for row in reader:

        match_id = row["match_id"]
        player_id = row.get("player_id", "").strip()
        player_name = row.get("player_name", "").strip()

        player_key = get_player_key(player_id, player_name)

        venue = venue_by_match.get(match_id, {})

        venue_name = venue.get("venue", row.get("venue", ""))
        venue_id = venue.get("venue_id", "")

        venue_key = venue.get("venue_key") or get_venue_key(
            venue_id, venue_name
        )

        match_type = row.get("match_type", "") or "Unknown"
        gender = row.get("gender", "") or "Unknown"

        key = (player_key, venue_key, match_type, gender)

        stats = batting_groups[key]

        stats["player_id"] = player_id
        stats["player_name"] = player_name
        stats["venue_id"] = venue_id
        stats["venue_key"] = venue_key
        stats["venue"] = venue_name
        stats["city"] = venue.get("city", row.get("city", ""))
        stats["match_type"] = match_type
        stats["gender"] = gender

        stats["matches"].add(match_id)
        stats["innings"] += 1
        stats["runs"] += number(row["runs"])
        stats["balls_faced"] += number(row["balls_faced"])
        stats["fours"] += number(row["fours"])
        stats["sixes"] += number(row["sixes"])
        stats["dismissals"] += number(row["dismissed"])
        stats["not_outs"] += number(row["not_out"])

        score = number(row["runs"])
        not_out = number(row["not_out"])

        if score > stats["highest_score"]:
            stats["highest_score"] = score
            stats["highest_score_not_out"] = not_out

        elif score == stats["highest_score"] and not_out:
            stats["highest_score_not_out"] = 1


batting_rows = []

for stats in batting_groups.values():

    runs = stats["runs"]
    balls = stats["balls_faced"]
    dismissals = stats["dismissals"]
    match_count = len(stats["matches"])

    batting_rows.append({
        "player_id": stats["player_id"],
        "player_name": stats["player_name"],
        "venue_id": stats["venue_id"],
        "venue_key": stats["venue_key"],
        "venue": stats["venue"],
        "city": stats["city"],
        "match_type": stats["match_type"],
        "gender": stats["gender"],
        "matches": match_count,
        "innings": stats["innings"],
        "runs": runs,
        "balls_faced": balls,
        "fours": stats["fours"],
        "sixes": stats["sixes"],
        "dismissals": dismissals,
        "not_outs": stats["not_outs"],
        "batting_average": round(runs / dismissals, 2) if dismissals else "",
        "strike_rate": round(runs * 100 / balls, 2) if balls else "",
        "highest_score": stats["highest_score"],
        "highest_score_not_out": stats["highest_score_not_out"],
        "sample_size": get_sample_size(match_count)
    })


# Calculate player bowling statistics at each venue
bowling_groups = defaultdict(lambda: {
    "player_id": "",
    "player_name": "",
    "venue_id": "",
    "venue_key": "",
    "venue": "",
    "city": "",
    "match_type": "",
    "gender": "",
    "balls_per_over": 6,
    "matches": set(),
    "innings": 0,
    "legal_balls": 0,
    "runs_conceded": 0,
    "wickets": 0,
    "dot_balls": 0,
    "wide_runs": 0,
    "noball_runs": 0
})

with BOWLING_FILE.open("r", newline="", encoding="utf-8") as file:

    reader = csv.DictReader(file)

    for row in reader:

        match_id = row["match_id"]
        player_id = row.get("player_id", "").strip()
        player_name = row.get("player_name", "").strip()

        player_key = get_player_key(player_id, player_name)

        venue = venue_by_match.get(match_id, {})

        venue_name = venue.get("venue", row.get("venue", ""))
        venue_id = venue.get("venue_id", "")

        venue_key = venue.get("venue_key") or get_venue_key(
            venue_id, venue_name
        )

        match_type = row.get("match_type", "") or "Unknown"
        gender = row.get("gender", "") or "Unknown"

        balls_per_over = venue.get("balls_per_over", 6)

        key = (
            player_key,
            venue_key,
            match_type,
            gender,
            balls_per_over
        )

        stats = bowling_groups[key]

        stats["player_id"] = player_id
        stats["player_name"] = player_name
        stats["venue_id"] = venue_id
        stats["venue_key"] = venue_key
        stats["venue"] = venue_name
        stats["city"] = venue.get("city", row.get("city", ""))
        stats["match_type"] = match_type
        stats["gender"] = gender
        stats["balls_per_over"] = balls_per_over

        stats["matches"].add(match_id)
        stats["innings"] += 1
        stats["legal_balls"] += number(row["legal_balls"])
        stats["runs_conceded"] += number(row["runs_conceded"])
        stats["wickets"] += number(row["wickets"])
        stats["dot_balls"] += number(row["dot_balls"])
        stats["wide_runs"] += number(row["wide_runs"])
        stats["noball_runs"] += number(row["noball_runs"])


bowling_rows = []

for stats in bowling_groups.values():

    balls = stats["legal_balls"]
    runs = stats["runs_conceded"]
    wickets = stats["wickets"]
    balls_per_over = stats["balls_per_over"]

    match_count = len(stats["matches"])

    overs = balls / balls_per_over if balls_per_over else 0

    bowling_rows.append({
        "player_id": stats["player_id"],
        "player_name": stats["player_name"],
        "venue_id": stats["venue_id"],
        "venue_key": stats["venue_key"],
        "venue": stats["venue"],
        "city": stats["city"],
        "match_type": stats["match_type"],
        "gender": stats["gender"],
        "matches": match_count,
        "innings": stats["innings"],
        "balls_per_over": balls_per_over,
        "legal_balls": balls,
        "overs_bowled_decimal": round(overs, 2),
        "overs_notation": f"{balls // balls_per_over}.{balls % balls_per_over}",
        "runs_conceded": runs,
        "wickets": wickets,
        "bowling_average": round(runs / wickets, 2) if wickets else "",
        "economy_rate": round(runs / overs, 2) if overs else "",
        "bowling_strike_rate": round(balls / wickets, 2) if wickets else "",
        "dot_balls": stats["dot_balls"],
        "dot_ball_percentage": round(
            stats["dot_balls"] * 100 / balls, 2
        ) if balls else "",
        "wide_runs": stats["wide_runs"],
        "noball_runs": stats["noball_runs"],
        "sample_size": get_sample_size(match_count)
    })


def save_csv(filename, columns, rows):

    path = DATA_DIR / filename

    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    print("Created:", path)


save_csv(
    "player_venue_batting_stats.csv",
    [
        "player_id", "player_name", "venue_id", "venue_key",
        "venue", "city", "match_type", "gender", "matches",
        "innings", "runs", "balls_faced", "fours", "sixes",
        "dismissals", "not_outs", "batting_average", "strike_rate",
        "highest_score", "highest_score_not_out", "sample_size"
    ],
    batting_rows
)

save_csv(
    "player_venue_bowling_stats.csv",
    [
        "player_id", "player_name", "venue_id", "venue_key",
        "venue", "city", "match_type", "gender", "matches",
        "innings", "balls_per_over", "legal_balls", "overs_bowled_decimal",
        "overs_notation", "runs_conceded", "wickets", "bowling_average",
        "economy_rate", "bowling_strike_rate", "dot_balls",
        "dot_ball_percentage", "wide_runs", "noball_runs", "sample_size"
    ],
    bowling_rows
)

print("\nPLAYER VENUE ANALYSIS COMPLETED")
print("===============================")
print("Player-venue batting records:", len(batting_rows))
print("Player-venue bowling records:", len(bowling_rows))
print("Files saved in:", DATA_DIR)
