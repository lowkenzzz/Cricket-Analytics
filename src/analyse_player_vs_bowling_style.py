
import csv
import json
from pathlib import Path
from collections import defaultdict, Counter

DATA_DIR = Path("data/processed")

DELIVERIES_FILE = DATA_DIR / "deliveries_clean.csv"
APPEARANCES_FILE = DATA_DIR / "match_players.csv"
METADATA_FILE = DATA_DIR / "player_metadata.csv"
VENUE_INNINGS_FILE = DATA_DIR / "venue_innings.csv"
VENUE_PROFILE_FILE = DATA_DIR / "venue_profiles.csv"
VENUE_STYLE_FILE = DATA_DIR / "venue_bowling_style_profiles.csv"
WEATHER_FILE = DATA_DIR / "match_weather_summary.csv"

OUTPUT_FILE = DATA_DIR / "player_batting_vs_bowling_style.csv"
WEATHER_OUTPUT_FILE = DATA_DIR / "player_batting_vs_bowling_style_weather.csv"

required_files = [
    DELIVERIES_FILE,
    APPEARANCES_FILE,
    METADATA_FILE,
    VENUE_INNINGS_FILE,
    VENUE_PROFILE_FILE,
    VENUE_STYLE_FILE,
    WEATHER_FILE
]

for path in required_files:

    if not path.exists():
        raise FileNotFoundError(f"Required file missing: {path}")


def clean(value):

    return str(value or "").strip()


def normalize_name(value):

    return " ".join(clean(value).casefold().split())


def number(value):

    try:
        return int(value)
    except (ValueError, TypeError):
        return 0


def player_key(player_id, player_name):

    if player_id:
        return "id:" + player_id.lower()

    return "name:" + normalize_name(player_name)


def venue_key(venue_id, venue_name):

    if venue_id:
        return "id:" + venue_id

    return "name:" + normalize_name(venue_name)


def sample_size(matches):

    if matches < 5:
        return "low"

    if matches < 20:
        return "medium"

    return "larger"


def read_csv(path):

    with path.open(
        "r", newline="", encoding="utf-8-sig"
    ) as file:

        return list(csv.DictReader(file))


def save_csv(path, columns, rows):

    with path.open(
        "w", newline="", encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=columns
        )

        writer.writeheader()
        writer.writerows(rows)

    print("Created:", path)


print("Loading cricket reference data...")


# Match each player name to their Cricsheet player ID
appearances = {}

for row in read_csv(APPEARANCES_FILE):

    key = (
        clean(row.get("match_id")),
        normalize_name(row.get("player_name"))
    )

    appearances[key] = {
        "player_id": clean(row.get("player_id")),
        "team": clean(row.get("team"))
    }


# Load bowling styles using player IDs
player_styles = {}

for row in read_csv(METADATA_FILE):

    player_id = clean(row.get("player_id")).lower()

    if player_id:

        player_styles[player_id] = {
            "bowling_type": clean(row.get("bowling_type")) or "unknown",
            "bowling_style": clean(row.get("bowling_style"))
        }


# Load venue details for every match and innings
venue_by_innings = {}

for row in read_csv(VENUE_INNINGS_FILE):

    key = (
        clean(row.get("match_id")),
        number(row.get("innings_number"))
    )

    venue_by_innings[key] = {
        "venue_id": clean(row.get("venue_id")),
        "venue_key": clean(row.get("venue_key")),
        "venue": clean(row.get("venue")),
        "city": clean(row.get("city")),
        "balls_per_over": number(
            row.get("balls_per_over")
        ) or 6
    }


# Load general venue profiles
venue_profiles = {}

for row in read_csv(VENUE_PROFILE_FILE):

    key = (
        clean(row.get("venue_key")),
        clean(row.get("match_type")) or "Unknown",
        clean(row.get("gender")) or "Unknown",
        number(row.get("innings_number")),
        number(row.get("balls_per_over")) or 6
    )

    venue_profiles[key] = row


# Load bowling-style venue profiles
style_profiles = {}

for row in read_csv(VENUE_STYLE_FILE):

    key = (
        clean(row.get("venue_key")),
        clean(row.get("match_type")) or "Unknown",
        clean(row.get("gender")) or "Unknown",
        clean(row.get("bowling_type")),
        number(row.get("balls_per_over")) or 6
    )

    style_profiles[key] = row


# Load weather summaries for each match
weather_by_match = {}

for row in read_csv(WEATHER_FILE):

    weather_by_match[clean(row.get("match_id"))] = row


WEATHER_FIELDS = {
    "temperature": "temperature_category",
    "humidity": "humidity_category",
    "precipitation": "precipitation_category",
    "wind": "wind_category"
}


BOWLER_WICKETS = {
    "bowled",
    "caught",
    "caught and bowled",
    "lbw",
    "stumped",
    "hit wicket"
}


def create_stats(metadata):

    return {
        **metadata,
        "matches": set(),
        "innings": set(),
        "bowlers": set(),
        "runs": 0,
        "balls_faced": 0,
        "fours": 0,
        "sixes": 0,
        "dot_balls": 0,
        "bowler_credited_dismissals": 0,
        "weather_statuses": Counter(),
        "weather_windows": Counter()
    }


def update_stats(
    stats,
    row,
    match_id,
    innings_number,
    batter_name,
    batter_id,
    bowler_id
):

    stats["matches"].add(match_id)

    stats["innings"].add(
        (match_id, innings_number)
    )

    if bowler_id:
        stats["bowlers"].add(bowler_id)
    else:
        stats["bowlers"].add(
            normalize_name(row.get("bowler"))
        )

    batter_runs = number(row.get("batter_runs"))
    total_runs = number(row.get("total_runs"))
    wide_runs = number(row.get("wide_runs"))
    legal_delivery = number(row.get("is_legal_delivery"))
    non_boundary = number(row.get("non_boundary"))

    stats["runs"] += batter_runs

    # A batter faces a no-ball but not a wide
    if wide_runs == 0:
        stats["balls_faced"] += 1

    if batter_runs == 4 and non_boundary == 0:
        stats["fours"] += 1

    if batter_runs == 6 and non_boundary == 0:
        stats["sixes"] += 1

    if legal_delivery == 1 and total_runs == 0:
        stats["dot_balls"] += 1

    # Count only wickets credited to the bowler
    wickets = json.loads(row.get("wickets_json") or "[]")

    batter_normalized = normalize_name(batter_name)

    for wicket in wickets:

        dismissed_player = normalize_name(
            wicket.get("player_out")
        )

        dismissal_kind = clean(
            wicket.get("kind")
        ).casefold()

        if (
            dismissed_player == batter_normalized
            and dismissal_kind in BOWLER_WICKETS
        ):
            stats["bowler_credited_dismissals"] += 1

    return stats


def build_output_row(stats, include_weather):

    runs = stats["runs"]
    balls = stats["balls_faced"]
    wickets = stats["bowler_credited_dismissals"]

    matches = len(stats["matches"])

    venue = venue_profiles.get(
        (
            stats["venue_key"],
            stats["match_type"],
            stats["gender"],
            stats["innings_number"],
            stats["balls_per_over"]
        ),
        {}
    )

    bowling_profile = style_profiles.get(
        (
            stats["venue_key"],
            stats["match_type"],
            stats["gender"],
            stats["bowling_type"],
            stats["balls_per_over"]
        ),
        {}
    )

    row = {

        "player_id": stats["player_id"],
        "player_name": stats["player_name"],

        "venue_id": stats["venue_id"],
        "venue_key": stats["venue_key"],
        "venue": stats["venue"],
        "city": stats["city"],

        "match_type": stats["match_type"],
        "gender": stats["gender"],
        "innings_number": stats["innings_number"],
        "balls_per_over": stats["balls_per_over"],
        "bowling_type": stats["bowling_type"],

        "matches": matches,
        "innings_exposed_to_style": len(stats["innings"]),
        "unique_bowlers": len(stats["bowlers"]),

        "runs": runs,
        "balls_faced": balls,
        "fours": stats["fours"],
        "sixes": stats["sixes"],
        "boundaries": stats["fours"] + stats["sixes"],

        "dot_balls": stats["dot_balls"],

        "dot_ball_percentage": (
            round(stats["dot_balls"] * 100 / balls, 2)
            if balls else ""
        ),

        "bowler_credited_dismissals": wickets,

        "strike_rate": (
            round(runs * 100 / balls, 2)
            if balls else ""
        ),

        "runs_per_bowler_credited_dismissal": (
            round(runs / wickets, 2)
            if wickets else ""
        ),

        "sample_size": sample_size(matches),

        # General historical venue context
        "venue_profile_matches": venue.get("match_count", ""),
        "venue_average_score": venue.get("average_score", ""),
        "venue_average_wickets": venue.get("average_wickets_lost", ""),
        "venue_average_run_rate": venue.get("average_run_rate", ""),

        # Historical venue performance for this bowling type
        "venue_style_matches": bowling_profile.get("matches", ""),
        "venue_style_economy_rate": bowling_profile.get("economy_rate", ""),
        "venue_style_wickets_per_100_balls": bowling_profile.get(
            "wickets_per_100_balls", ""
        ),
        "venue_style_sample_size": bowling_profile.get("sample_size", "")
    }

    if include_weather:

        row["weather_condition"] = stats["weather_condition"]
        row["weather_category"] = stats["weather_category"]

        row["weather_matches"] = matches

        row["weather_coverage_status"] = (
            stats["weather_statuses"].most_common(1)[0][0]
            if stats["weather_statuses"] else ""
        )

        row["weather_window"] = (
            stats["weather_windows"].most_common(1)[0][0]
            if stats["weather_windows"] else ""
        )

    return row


def build_columns(include_weather):

    columns = [
        "player_id",
        "player_name",
        "venue_id",
        "venue_key",
        "venue",
        "city",
        "match_type",
        "gender",
        "innings_number",
        "balls_per_over",
        "bowling_type",
        "matches",
        "innings_exposed_to_style",
        "unique_bowlers",
        "runs",
        "balls_faced",
        "fours",
        "sixes",
        "boundaries",
        "dot_balls",
        "dot_ball_percentage",
        "bowler_credited_dismissals",
        "strike_rate",
        "runs_per_bowler_credited_dismissal",
        "sample_size",
        "venue_profile_matches",
        "venue_average_score",
        "venue_average_wickets",
        "venue_average_run_rate",
        "venue_style_matches",
        "venue_style_economy_rate",
        "venue_style_wickets_per_100_balls",
        "venue_style_sample_size"
    ]

    if include_weather:

        columns += [
            "weather_condition",
            "weather_category",
            "weather_matches",
            "weather_coverage_status",
            "weather_window"
        ]

    return columns


batting_groups = defaultdict(dict)
weather_groups = defaultdict(dict)

total_deliveries = 0
missing_player_ids = 0
unknown_bowling_styles = 0
missing_venue_records = 0
missing_weather_records = 0

print("\nProcessing cricket deliveries...")


with DELIVERIES_FILE.open(
    "r", newline="", encoding="utf-8"
) as file:

    reader = csv.DictReader(file)

    for row in reader:

        total_deliveries += 1

        match_id = clean(row.get("match_id"))
        innings_number = number(row.get("innings_number"))

        # Exclude Super Overs from normal cricket statistics
        if number(row.get("is_super_over")) == 1:
            continue

        batter_name = clean(row.get("batter"))
        bowler_name = clean(row.get("bowler"))

        if not batter_name or not bowler_name:
            continue

        # Identify batter and bowler using match-specific player records
        batter_reference = appearances.get(
            (match_id, normalize_name(batter_name)),
            {}
        )

        bowler_reference = appearances.get(
            (match_id, normalize_name(bowler_name)),
            {}
        )

        batter_id = clean(
            batter_reference.get("player_id")
        ).lower()

        bowler_id = clean(
            bowler_reference.get("player_id")
        ).lower()

        if not batter_id:
            missing_player_ids += 1

        # Identify bowling style
        bowler_metadata = player_styles.get(
            bowler_id, {}
        )

        bowling_type = (
            clean(bowler_metadata.get("bowling_type"))
            or "unknown"
        ).lower()

        if bowling_type not in {
            "pace", "spin", "mixed", "unknown"
        }:
            bowling_type = "unknown"

        if bowling_type == "unknown":
            unknown_bowling_styles += 1

        batter_identity = player_key(
            batter_id, batter_name
        )

        # Identify venue and format
        venue = venue_by_innings.get(
            (match_id, innings_number)
        )

        if venue is None:

            missing_venue_records += 1

            venue = {
                "venue_id": "",
                "venue": "",
                "city": "",
                "venue_key": "unknown",
                "balls_per_over": 6
            }

        venue_name = venue.get("venue", "")

        current_venue_key = (
            venue.get("venue_key")
            or venue_key(
                venue.get("venue_id", ""),
                venue_name
            )
        )

        match_type = clean(
            row.get("match_type")
        ) or "Unknown"

        gender = clean(
            row.get("gender")
        ) or "Unknown"

        # Get weather categories
        weather = weather_by_match.get(match_id, {})

        if not weather:
            missing_weather_records += 1

        metadata = {
            "player_id": batter_id,
            "player_name": batter_name,
            "venue_id": venue.get("venue_id", ""),
            "venue_key": current_venue_key,
            "venue": venue_name or "Unknown",
            "city": venue.get("city", ""),
            "match_type": match_type,
            "gender": gender,
            "innings_number": innings_number,
            "balls_per_over": venue["balls_per_over"],
            "bowling_type": bowling_type
        }

        # Base grouping: player + venue + bowling type
        base_key = (
            batter_identity,
            current_venue_key,
            match_type,
            gender,
            innings_number,
            bowling_type,
            venue["balls_per_over"]
        )

        base_record = batting_groups[base_key]

        if not base_record:
            base_record.update(create_stats(metadata))

        update_stats(
            base_record,
            row,
            match_id,
            innings_number,
            batter_name,
            batter_id,
            bowler_id
        )

        # Weather-specific grouping
        for condition_type, weather_field in WEATHER_FIELDS.items():

            category = clean(
                weather.get(weather_field)
            ) or "unavailable"

            weather_key = base_key + (
                condition_type,
                category
            )

            weather_record = weather_groups[weather_key]

            if not weather_record:

                weather_metadata = {
                    **metadata,
                    "weather_condition": condition_type,
                    "weather_category": category
                }

                weather_record.update(
                    create_stats(weather_metadata)
                )

            weather_record["weather_statuses"][
                weather.get("weather_coverage_status", "unavailable")
            ] += 1

            weather_record["weather_windows"][
                weather.get("weather_window", "unavailable")
            ] += 1

            update_stats(
                weather_record,
                row,
                match_id,
                innings_number,
                batter_name,
                batter_id,
                bowler_id
            )

        if total_deliveries % 1000000 == 0:
            print("Deliveries processed:", total_deliveries)


# Prepare base output
base_rows = [
    build_output_row(stats, False)
    for stats in batting_groups.values()
]

# Prepare weather-based output
weather_rows = [
    build_output_row(stats, True)
    for stats in weather_groups.values()
]


save_csv(
    OUTPUT_FILE,
    build_columns(False),
    base_rows
)

save_csv(
    WEATHER_OUTPUT_FILE,
    build_columns(True),
    weather_rows
)


print("\nADVANCED PLAYER ANALYSIS COMPLETED")
print("==================================")
print("Deliveries processed:", total_deliveries)
print("Missing batter player IDs:", missing_player_ids)
print("Unknown bowling-style deliveries:", unknown_bowling_styles)
print("Missing venue records:", missing_venue_records)
print("Deliveries without weather records:", missing_weather_records)
print("Player-venue-style records:", len(base_rows))
print("Player-venue-style-weather records:", len(weather_rows))
print("Output:", OUTPUT_FILE)
print("Output:", WEATHER_OUTPUT_FILE)
