
import csv
from pathlib import Path
from collections import defaultdict

DATA_DIR = Path("data/processed")

WEATHER_FILE = DATA_DIR / "match_weather_summary.csv"
BATTING_FILE = DATA_DIR / "player_batting_innings.csv"
BOWLING_FILE = DATA_DIR / "player_bowling_innings.csv"
VENUE_INNINGS_FILE = DATA_DIR / "venue_innings.csv"

BAT_INNINGS_OUTPUT = DATA_DIR / "player_batting_weather_innings.csv"
BOWL_INNINGS_OUTPUT = DATA_DIR / "player_bowling_weather_innings.csv"

BAT_STATS_OUTPUT = DATA_DIR / "player_batting_condition_stats.csv"
BOWL_STATS_OUTPUT = DATA_DIR / "player_bowling_condition_stats.csv"

required_files = [
    WEATHER_FILE,
    BATTING_FILE,
    BOWLING_FILE,
    VENUE_INNINGS_FILE
]

for path in required_files:

    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Complete the previous milestones first."
        )


def number(value):

    try:
        return int(float(value))
    except (ValueError, TypeError):
        return 0


def sample_size(matches):

    if matches < 5:
        return "low"

    if matches < 20:
        return "medium"

    return "larger"


def player_key(player_id, player_name):

    if player_id:
        return "id:" + player_id

    return "name:" + " ".join(
        player_name.casefold().split()
    )


def save_csv(path, columns, rows):

    with path.open(
        "w", newline="", encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(file, fieldnames=columns)

        writer.writeheader()
        writer.writerows(rows)

    print("Created:", path)


# Load match-level weather information
weather_by_match = {}

with WEATHER_FILE.open(
    "r", newline="", encoding="utf-8"
) as file:

    for row in csv.DictReader(file):

        weather_by_match[row["match_id"]] = row


# Get the correct balls-per-over value for every innings
balls_per_over_lookup = {}

with VENUE_INNINGS_FILE.open(
    "r", newline="", encoding="utf-8"
) as file:

    for row in csv.DictReader(file):

        key = (
            row["match_id"],
            number(row["innings_number"])
        )

        balls_per_over_lookup[key] = (
            number(row.get("balls_per_over")) or 6
        )


WEATHER_COLUMNS = [
    "match_start_date",
    "match_end_date",
    "match_days",
    "weather_days_available",
    "temperature_coverage_days",
    "humidity_coverage_days",
    "precipitation_coverage_days",
    "wind_coverage_days",
    "temperature_mean_c",
    "temperature_max_c",
    "temperature_min_c",
    "humidity_mean_percent",
    "precipitation_total_mm",
    "precipitation_mean_mm_day",
    "rain_days",
    "wind_speed_mean_m_s",
    "wind_direction_mean_deg",
    "temperature_category",
    "humidity_category",
    "precipitation_category",
    "wind_category",
    "weather_coverage_status",
    "weather_window",
    "weather_source"
]

CONDITION_FIELDS = {
    "temperature": "temperature_category",
    "humidity": "humidity_category",
    "precipitation": "precipitation_category",
    "wind": "wind_category"
}


# Attach match-level weather to individual batting innings
batting_innings_rows = []

with BATTING_FILE.open(
    "r", newline="", encoding="utf-8"
) as file:

    reader = csv.DictReader(file)
    original_columns = reader.fieldnames or []

    if not original_columns:
        raise ValueError("Batting innings file has no header.")

    output_columns = original_columns + WEATHER_COLUMNS

    for row in reader:

        weather = weather_by_match.get(
            row["match_id"], {}
        )

        enriched = dict(row)

        for column in WEATHER_COLUMNS:
            enriched[column] = weather.get(column, "")

        batting_innings_rows.append(enriched)


save_csv(
    BAT_INNINGS_OUTPUT,
    output_columns,
    batting_innings_rows
)


# Attach match-level weather to individual bowling innings
bowling_innings_rows = []

with BOWLING_FILE.open(
    "r", newline="", encoding="utf-8"
) as file:

    reader = csv.DictReader(file)
    original_columns = reader.fieldnames or []

    if not original_columns:
        raise ValueError("Bowling innings file has no header.")

    bowling_columns = original_columns + [
        column for column in WEATHER_COLUMNS
        if column not in original_columns
    ]

    if "balls_per_over" not in bowling_columns:
        bowling_columns.append("balls_per_over")

    for row in reader:

        weather = weather_by_match.get(
            row["match_id"], {}
        )

        enriched = dict(row)

        for column in WEATHER_COLUMNS:
            enriched[column] = weather.get(column, "")

        key = (
            row["match_id"],
            number(row["innings_number"])
        )

        enriched["balls_per_over"] = (
            balls_per_over_lookup.get(key, 6)
        )

        bowling_innings_rows.append(enriched)


save_csv(
    BOWL_INNINGS_OUTPUT,
    bowling_columns,
    bowling_innings_rows
)


# Calculate batting statistics for every condition category
batting_groups = defaultdict(lambda: {
    "player_id": "",
    "player_name": "",
    "match_type": "",
    "gender": "",
    "condition_type": "",
    "condition_category": "",
    "matches": set(),
    "innings": 0,
    "runs": 0,
    "balls_faced": 0,
    "dismissals": 0,
    "not_outs": 0,
    "fours": 0,
    "sixes": 0,
    "highest_score": 0,
    "highest_score_not_out": 0
})


for row in batting_innings_rows:

    player_id = row.get("player_id", "").strip()
    name = row.get("player_name", "").strip()

    if not name:
        continue

    identity = player_key(player_id, name)

    match_type = row.get("match_type", "") or "Unknown"
    gender = row.get("gender", "") or "Unknown"

    for condition_type, column in CONDITION_FIELDS.items():

        category = row.get(column, "").strip()

        if not category:
            continue

        key = (
            identity,
            match_type,
            gender,
            condition_type,
            category
        )

        stats = batting_groups[key]

        stats["player_id"] = player_id
        stats["player_name"] = name
        stats["match_type"] = match_type
        stats["gender"] = gender
        stats["condition_type"] = condition_type
        stats["condition_category"] = category

        stats["matches"].add(row["match_id"])
        stats["innings"] += 1
        stats["runs"] += number(row["runs"])
        stats["balls_faced"] += number(row["balls_faced"])
        stats["dismissals"] += number(row["dismissed"])
        stats["not_outs"] += number(row["not_out"])
        stats["fours"] += number(row["fours"])
        stats["sixes"] += number(row["sixes"])

        score = number(row["runs"])
        not_out = number(row["not_out"])

        if score > stats["highest_score"]:

            stats["highest_score"] = score
            stats["highest_score_not_out"] = not_out

        elif score == stats["highest_score"] and not_out:

            stats["highest_score_not_out"] = 1


batting_stats_rows = []

for stats in batting_groups.values():

    runs = stats["runs"]
    balls = stats["balls_faced"]
    dismissals = stats["dismissals"]

    matches = len(stats["matches"])

    batting_stats_rows.append({
        "player_id": stats["player_id"],
        "player_name": stats["player_name"],
        "match_type": stats["match_type"],
        "gender": stats["gender"],
        "condition_type": stats["condition_type"],
        "condition_category": stats["condition_category"],
        "matches": matches,
        "innings": stats["innings"],
        "runs": runs,
        "balls_faced": balls,
        "dismissals": dismissals,
        "not_outs": stats["not_outs"],
        "fours": stats["fours"],
        "sixes": stats["sixes"],
        "batting_average": (
            round(runs / dismissals, 2)
            if dismissals else ""
        ),
        "strike_rate": (
            round(runs * 100 / balls, 2)
            if balls else ""
        ),
        "highest_score": stats["highest_score"],
        "highest_score_not_out": stats["highest_score_not_out"],
        "sample_size": sample_size(matches)
    })


# Calculate bowling statistics for every condition category
bowling_groups = defaultdict(lambda: {
    "player_id": "",
    "player_name": "",
    "match_type": "",
    "gender": "",
    "condition_type": "",
    "condition_category": "",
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


for row in bowling_innings_rows:

    player_id = row.get("player_id", "").strip()
    name = row.get("player_name", "").strip()

    if not name:
        continue

    identity = player_key(player_id, name)

    match_type = row.get("match_type", "") or "Unknown"
    gender = row.get("gender", "") or "Unknown"

    balls_per_over = number(row.get("balls_per_over")) or 6

    for condition_type, column in CONDITION_FIELDS.items():

        category = row.get(column, "").strip()

        if not category:
            continue

        key = (
            identity,
            match_type,
            gender,
            condition_type,
            category,
            balls_per_over
        )

        stats = bowling_groups[key]

        stats["player_id"] = player_id
        stats["player_name"] = name
        stats["match_type"] = match_type
        stats["gender"] = gender
        stats["condition_type"] = condition_type
        stats["condition_category"] = category
        stats["balls_per_over"] = balls_per_over

        stats["matches"].add(row["match_id"])
        stats["innings"] += 1
        stats["legal_balls"] += number(row["legal_balls"])
        stats["runs_conceded"] += number(row["runs_conceded"])
        stats["wickets"] += number(row["wickets"])
        stats["dot_balls"] += number(row["dot_balls"])
        stats["wide_runs"] += number(row["wide_runs"])
        stats["noball_runs"] += number(row["noball_runs"])


bowling_stats_rows = []

for stats in bowling_groups.values():

    balls = stats["legal_balls"]
    runs = stats["runs_conceded"]
    wickets = stats["wickets"]

    balls_per_over = stats["balls_per_over"]

    matches = len(stats["matches"])

    overs = balls / balls_per_over if balls_per_over else 0

    bowling_stats_rows.append({
        "player_id": stats["player_id"],
        "player_name": stats["player_name"],
        "match_type": stats["match_type"],
        "gender": stats["gender"],
        "condition_type": stats["condition_type"],
        "condition_category": stats["condition_category"],
        "matches": matches,
        "innings": stats["innings"],
        "legal_balls": balls,
        "balls_per_over": balls_per_over,
        "overs_bowled": round(overs, 2),
        "runs_conceded": runs,
        "wickets": wickets,
        "bowling_average": (
            round(runs / wickets, 2)
            if wickets else ""
        ),
        "economy_rate": (
            round(runs / overs, 2)
            if overs else ""
        ),
        "bowling_strike_rate": (
            round(balls / wickets, 2)
            if wickets else ""
        ),
        "dot_balls": stats["dot_balls"],
        "dot_ball_percentage": (
            round(stats["dot_balls"] * 100 / balls, 2)
            if balls else ""
        ),
        "wide_runs": stats["wide_runs"],
        "noball_runs": stats["noball_runs"],
        "sample_size": sample_size(matches)
    })


# Save final condition-based statistics
BAT_COLUMNS = [
    "player_id",
    "player_name",
    "match_type",
    "gender",
    "condition_type",
    "condition_category",
    "matches",
    "innings",
    "runs",
    "balls_faced",
    "dismissals",
    "not_outs",
    "fours",
    "sixes",
    "batting_average",
    "strike_rate",
    "highest_score",
    "highest_score_not_out",
    "sample_size"
]

BOWL_COLUMNS = [
    "player_id",
    "player_name",
    "match_type",
    "gender",
    "condition_type",
    "condition_category",
    "matches",
    "innings",
    "legal_balls",
    "balls_per_over",
    "overs_bowled",
    "runs_conceded",
    "wickets",
    "bowling_average",
    "economy_rate",
    "bowling_strike_rate",
    "dot_balls",
    "dot_ball_percentage",
    "wide_runs",
    "noball_runs",
    "sample_size"
]

save_csv(
    BAT_STATS_OUTPUT,
    BAT_COLUMNS,
    batting_stats_rows
)

save_csv(
    BOWL_STATS_OUTPUT,
    BOWL_COLUMNS,
    bowling_stats_rows
)


print("\nPLAYER CONDITION ANALYSIS COMPLETED")
print("====================================")
print("Matches with weather:", len(weather_by_match))
print("Batting innings analysed:", len(batting_innings_rows))
print("Bowling innings analysed:", len(bowling_innings_rows))
print("Batting condition records:", len(batting_stats_rows))
print("Bowling condition records:", len(bowling_stats_rows))
print("Files saved in:", DATA_DIR)
