
import csv
from collections import defaultdict
from pathlib import Path

DATA_DIR = Path("data/processed")

BOWLING_FILE = DATA_DIR / "player_bowling_innings.csv"
METADATA_FILE = DATA_DIR / "player_metadata.csv"
VENUE_FILE = DATA_DIR / "venue_innings.csv"

PROFILE_FILE = DATA_DIR / "venue_bowling_style_profiles.csv"
COMPARISON_FILE = DATA_DIR / "venue_pace_spin_comparison.csv"

required_files = [
    BOWLING_FILE,
    METADATA_FILE,
    VENUE_FILE
]

for path in required_files:
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")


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


# Load player bowling-style metadata
player_styles = {}

with METADATA_FILE.open(
    "r", newline="", encoding="utf-8"
) as file:

    for row in csv.DictReader(file):

        player_id = row.get("player_id", "").strip().lower()

        if player_id:

            player_styles[player_id] = {
                "bowling_type": row.get("bowling_type", "unknown"),
                "bowling_style": row.get("bowling_style", "")
            }


# Load venue information for every match
venue_by_match = {}

with VENUE_FILE.open(
    "r", newline="", encoding="utf-8"
) as file:

    for row in csv.DictReader(file):

        match_id = row["match_id"]

        if match_id not in venue_by_match:

            venue_by_match[match_id] = {
                "venue_id": row.get("venue_id", ""),
                "venue_key": row.get("venue_key", ""),
                "venue": row.get("venue", ""),
                "city": row.get("city", ""),
                "balls_per_over": number(
                    row.get("balls_per_over")
                ) or 6
            }


# Group bowling records by ground and bowling type
groups = defaultdict(lambda: {
    "venue_id": "",
    "venue_key": "",
    "venue": "",
    "city": "",
    "match_type": "",
    "gender": "",
    "bowling_type": "",
    "matches": set(),
    "bowlers": set(),
    "innings": 0,
    "legal_balls": 0,
    "runs_conceded": 0,
    "wickets": 0,
    "dot_balls": 0,
    "balls_per_over": 6
})

missing_venue_records = 0
total_bowling_records = 0

print("Analysing venue bowling styles...")


with BOWLING_FILE.open(
    "r", newline="", encoding="utf-8"
) as file:

    reader = csv.DictReader(file)

    for row in reader:

        total_bowling_records += 1

        match_id = row["match_id"]

        venue = venue_by_match.get(match_id)

        if venue is None:
            missing_venue_records += 1
            continue

        player_id = row.get("player_id", "").strip().lower()
        player_name = row.get("player_name", "").strip()

        metadata = player_styles.get(player_id, {})

        bowling_type = metadata.get(
            "bowling_type", "unknown"
        )

        if bowling_type not in {
            "pace", "spin", "mixed", "unknown"
        }:
            bowling_type = "unknown"

        balls_per_over = venue["balls_per_over"]

        key = (
            venue["venue_key"],
            row.get("match_type", "") or "Unknown",
            row.get("gender", "") or "Unknown",
            bowling_type,
            balls_per_over
        )

        stats = groups[key]

        stats["venue_id"] = venue["venue_id"]
        stats["venue_key"] = venue["venue_key"]
        stats["venue"] = venue["venue"]
        stats["city"] = venue["city"]
        stats["match_type"] = row.get("match_type", "")
        stats["gender"] = row.get("gender", "")
        stats["bowling_type"] = bowling_type
        stats["balls_per_over"] = balls_per_over

        stats["matches"].add(match_id)
        stats["innings"] += 1

        stats["bowlers"].add(
            player_id if player_id else player_name.casefold()
        )

        stats["legal_balls"] += number(row["legal_balls"])
        stats["runs_conceded"] += number(row["runs_conceded"])
        stats["wickets"] += number(row["wickets"])
        stats["dot_balls"] += number(row["dot_balls"])


# Generate bowling-style venue profiles
profile_rows = []

for stats in groups.values():

    balls = stats["legal_balls"]
    runs = stats["runs_conceded"]
    wickets = stats["wickets"]
    balls_per_over = stats["balls_per_over"]

    matches = len(stats["matches"])

    overs = (
        balls / balls_per_over
        if balls_per_over else 0
    )

    profile_rows.append({

        "venue_id": stats["venue_id"],
        "venue_key": stats["venue_key"],
        "venue": stats["venue"],
        "city": stats["city"],
        "match_type": stats["match_type"],
        "gender": stats["gender"],
        "balls_per_over": stats["balls_per_over"],
        "bowling_type": stats["bowling_type"],

        "matches": matches,
        "innings": stats["innings"],
        "unique_bowlers": len(stats["bowlers"]),

        "legal_balls": balls,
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

        "wickets_per_100_balls": (
            round(wickets * 100 / balls, 2)
            if balls else ""
        ),

        "dot_ball_percentage": (
            round(stats["dot_balls"] * 100 / balls, 2)
            if balls else ""
        ),

        "sample_size": sample_size(matches)
    })


PROFILE_COLUMNS = [
    "venue_id",
    "venue_key",
    "venue",
    "city",
    "match_type",
    "gender",
    "balls_per_over",
    "bowling_type",
    "matches",
    "innings",
    "unique_bowlers",
    "legal_balls",
    "overs_bowled",
    "runs_conceded",
    "wickets",
    "bowling_average",
    "economy_rate",
    "bowling_strike_rate",
    "wickets_per_100_balls",
    "dot_ball_percentage",
    "sample_size"
]

save_csv(
    PROFILE_FILE,
    PROFILE_COLUMNS,
    profile_rows
)


# Compare pace and spin performance at each venue
comparison_groups = defaultdict(dict)

for row in profile_rows:

    key = (
        row["venue_key"],
        row["match_type"],
        row["gender"],
        row["balls_per_over"]
    )

    comparison_groups[key][row["bowling_type"]] = row


comparison_rows = []

MIN_MATCHES = 5
MIN_LEGAL_BALLS = 300

for key, profiles in comparison_groups.items():

    venue_key, match_type, gender, balls_per_over = key

    pace = profiles.get("pace", {})
    spin = profiles.get("spin", {})

    pace_balls = number(pace.get("legal_balls"))
    spin_balls = number(spin.get("legal_balls"))

    pace_matches = number(pace.get("matches"))
    spin_matches = number(spin.get("matches"))

    pace_rate_value = pace.get("wickets_per_100_balls")
    spin_rate_value = spin.get("wickets_per_100_balls")

    pace_wickets_rate = (
        float(pace_rate_value)
        if pace_rate_value not in ("", None)
        else None
    )

    spin_wickets_rate = (
        float(spin_rate_value)
        if spin_rate_value not in ("", None)
        else None
    )

    pace_economy = (
        pace.get("economy_rate", "")
    )

    spin_economy = (
        spin.get("economy_rate", "")
    )

    # Require sufficient observations for both styles
    reliable_sample = (
    pace_matches >= MIN_MATCHES
    and spin_matches >= MIN_MATCHES
    and pace_balls >= MIN_LEGAL_BALLS
    and spin_balls >= MIN_LEGAL_BALLS
    and pace_wickets_rate is not None
    and spin_wickets_rate is not None
    )

    if not reliable_sample:

        higher_wicket_rate = "insufficient_sample"

    elif pace_wickets_rate > spin_wickets_rate:

        higher_wicket_rate = "pace"

    elif spin_wickets_rate > pace_wickets_rate:

        higher_wicket_rate = "spin"

    else:

        higher_wicket_rate = "similar"

    example = pace or spin

    comparison_rows.append({

        "venue_id": example.get("venue_id", ""),
        "venue_key": venue_key,
        "venue": example.get("venue", ""),
        "city": example.get("city", ""),
        "match_type": match_type,
        "gender": gender,
        "balls_per_over": balls_per_over,

        "pace_matches": pace_matches,
        "spin_matches": spin_matches,

        "pace_legal_balls": pace_balls,
        "spin_legal_balls": spin_balls,

        "pace_wickets": number(pace.get("wickets")),
        "spin_wickets": number(spin.get("wickets")),

        "pace_wickets_per_100_balls": (
            pace.get("wickets_per_100_balls", "")
        ),

        "spin_wickets_per_100_balls": (
            spin.get("wickets_per_100_balls", "")
        ),

        "pace_economy": pace_economy,
        "spin_economy": spin_economy,

        "higher_observed_wicket_rate": higher_wicket_rate,

        "sample_status": (
            "sufficient_for_basic_comparison"
            if reliable_sample
            else "insufficient_sample"
        ),

        "interpretation": (
            "Historical bowling outcomes only; "
            "not a direct pitch measurement."
        )
    })


COMPARISON_COLUMNS = [
    "venue_id",
    "venue_key",
    "venue",
    "city",
    "match_type",
    "gender",
    "balls_per_over",
    "pace_matches",
    "spin_matches",
    "pace_legal_balls",
    "spin_legal_balls",
    "pace_wickets",
    "spin_wickets",
    "pace_wickets_per_100_balls",
    "spin_wickets_per_100_balls",
    "pace_economy",
    "spin_economy",
    "higher_observed_wicket_rate",
    "sample_status",
    "interpretation"
]

save_csv(
    COMPARISON_FILE,
    COMPARISON_COLUMNS,
    comparison_rows
)


print("\nVENUE BOWLING-STYLE ANALYSIS COMPLETED")
print("======================================")
print("Bowling records processed:", total_bowling_records)
print("Missing venue records:", missing_venue_records)
print("Venue-style profiles:", len(profile_rows))
print("Pace-spin comparisons:", len(comparison_rows))
print("Output:", PROFILE_FILE)
print("Output:", COMPARISON_FILE)
