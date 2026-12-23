
import csv
import json
from pathlib import Path
from collections import defaultdict

DATA_DIR = Path("data/processed")
OUTPUT_DIR = Path("outputs")

BOWLING_FILE = DATA_DIR / "player_bowling_innings.csv"
DELIVERIES_FILE = DATA_DIR / "deliveries_clean.csv"
APPEARANCES_FILE = DATA_DIR / "match_players.csv"
METADATA_FILE = DATA_DIR / "player_metadata.csv"
VENUE_INNINGS_FILE = DATA_DIR / "venue_innings.csv"
VENUE_STYLE_FILE = DATA_DIR / "venue_bowling_style_profiles.csv"
BATTER_STYLE_FILE = DATA_DIR / "player_batting_vs_bowling_style.csv"
WEATHER_FILE = DATA_DIR / "match_weather_summary.csv"
BATTER_WEATHER_FILE = DATA_DIR / "player_batting_vs_bowling_style_weather.csv"

REPORT_FILE = OUTPUT_DIR / "bowling_style_validation_report.txt"
MISMATCH_FILE = OUTPUT_DIR / "bowling_style_validation_mismatches.csv"

required_files = [
    BOWLING_FILE,
    DELIVERIES_FILE,
    APPEARANCES_FILE,
    METADATA_FILE,
    VENUE_INNINGS_FILE,
    VENUE_STYLE_FILE,
    BATTER_STYLE_FILE,
    WEATHER_FILE,
    BATTER_WEATHER_FILE
]

for path in required_files:
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")


def read_csv(path):

    with path.open(
        "r", newline="", encoding="utf-8-sig"
    ) as file:

        return list(csv.DictReader(file))


def clean(value):

    return str(value or "").strip()


def number(value):

    try:
        return int(value)
    except (ValueError, TypeError):
        return 0


def normalize_name(value):

    return " ".join(clean(value).casefold().split())


def get_player_key(player_id, name):

    if player_id:
        return "id:" + player_id.lower()

    return "name:" + normalize_name(name)


def get_style(player_id, style_map):

    style = style_map.get(
        player_id.lower(), "unknown"
    ) if player_id else "unknown"

    if style not in {"pace", "spin", "mixed", "unknown"}:
        return "unknown"

    return style


def save_mismatches(rows):

    columns = [
        "validation",
        "issue",
        "group_key",
        "field",
        "expected",
        "actual"
    ]

    with MISMATCH_FILE.open(
        "w", newline="", encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file, fieldnames=columns
        )

        writer.writeheader()
        writer.writerows(rows)


def values_equal(expected, actual):

    if expected in ("", None) and actual in ("", None):
        return True

    try:

        expected_number = float(expected)
        actual_number = float(actual)

        return abs(expected_number - actual_number) < 0.011

    except (ValueError, TypeError):

        return str(expected) == str(actual)


def performance_metrics(stats):

    runs = stats["runs"]
    balls = stats["balls_faced"]
    wickets = stats["bowler_credited_dismissals"]

    return {
        "matches": len(stats["matches"]),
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
        )
    }


def update_batter_stats(stats, row, match_id, innings_number,
                        batter_name, bowler_id, bowler_name):

    stats["matches"].add(match_id)
    stats["innings"].add((match_id, innings_number))

    stats["bowlers"].add(
        bowler_id if bowler_id else normalize_name(bowler_name)
    )

    batter_runs = number(row["batter_runs"])
    total_runs = number(row["total_runs"])
    wide_runs = number(row["wide_runs"])
    legal_delivery = number(row["is_legal_delivery"])
    non_boundary = number(row["non_boundary"])

    stats["runs"] += batter_runs

    if wide_runs == 0:
        stats["balls_faced"] += 1

    if batter_runs == 4 and non_boundary == 0:
        stats["fours"] += 1

    if batter_runs == 6 and non_boundary == 0:
        stats["sixes"] += 1

    if legal_delivery == 1 and total_runs == 0:
        stats["dot_balls"] += 1

    wickets = json.loads(row.get("wickets_json") or "[]")

    for wicket in wickets:

        dismissed = normalize_name(
            wicket.get("player_out")
        )

        kind = clean(
            wicket.get("kind")
        ).casefold()

        if (
            dismissed == normalize_name(batter_name)
            and kind in {
                "bowled",
                "caught",
                "caught and bowled",
                "lbw",
                "stumped",
                "hit wicket"
            }
        ):
            stats["bowler_credited_dismissals"] += 1


def compare_grouped_table(
    label,
    expected_groups,
    actual_rows,
    weather=False
):

    issues = []

    actual_groups = {}

    def make_key(row):

        key = (
            get_player_key(
                clean(row.get("player_id")),
                clean(row.get("player_name"))
            ),
            clean(row.get("venue_key")),
            clean(row.get("match_type")) or "Unknown",
            clean(row.get("gender")) or "Unknown",
            number(row.get("innings_number")),
            clean(row.get("bowling_type")) or "unknown",
            number(row.get("balls_per_over")) or 6
        )

        if weather:

            key += (
                clean(row.get("weather_condition")),
                clean(row.get("weather_category"))
            )

        return key

    for row in actual_rows:

        key = make_key(row)

        if key in actual_groups:

            issues.append({
                "validation": label,
                "issue": "duplicate_output_group",
                "group_key": str(key),
                "field": "",
                "expected": "",
                "actual": ""
            })

        else:

            actual_groups[key] = row

    all_keys = set(expected_groups) | set(actual_groups)

    metric_fields = [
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
        "runs_per_bowler_credited_dismissal"
    ]

    expected_group_count = len(expected_groups)
    actual_group_count = len(actual_groups)

    for key in all_keys:

        expected_stats = expected_groups.get(key)
        actual = actual_groups.get(key)

        if expected_stats is None:

            issues.append({
                "validation": label,
                "issue": "unexpected_output_group",
                "group_key": str(key),
                "field": "",
                "expected": "No group",
                "actual": "Group exists"
            })

            continue

        if actual is None:

            issues.append({
                "validation": label,
                "issue": "missing_output_group",
                "group_key": str(key),
                "field": "",
                "expected": "Group exists",
                "actual": "Missing"
            })

            continue

        expected_metrics = performance_metrics(
            expected_stats
        )

        for field in metric_fields:

            expected_value = expected_metrics[field]
            actual_value = actual.get(field, "")

            if not values_equal(
                expected_value,
                actual_value
            ):

                issues.append({
                    "validation": label,
                    "issue": "metric_mismatch",
                    "group_key": str(key),
                    "field": field,
                    "expected": expected_value,
                    "actual": actual_value
                })

    return {
        "expected_groups": expected_group_count,
        "actual_groups": actual_group_count,
        "passed": len(issues) == 0,
        "issues": issues
    }


print("\nLOADING VALIDATION DATA")
print("=======================")


# Load player bowling styles
style_map = {}

for row in read_csv(METADATA_FILE):

    player_id = clean(row.get("player_id")).lower()

    if player_id:

        style_map[player_id] = (
            clean(row.get("bowling_type")) or "unknown"
        )


# Load match-specific player identity
appearances = {}

for row in read_csv(APPEARANCES_FILE):

    key = (
        clean(row.get("match_id")),
        normalize_name(row.get("player_name"))
    )

    appearances[key] = {
        "player_id": clean(row.get("player_id")).lower()
    }


# Load venue per match and innings
venue_by_innings = {}

for row in read_csv(VENUE_INNINGS_FILE):

    key = (
        clean(row.get("match_id")),
        number(row.get("innings_number"))
    )

    venue_by_innings[key] = {
        "venue_key": clean(row.get("venue_key")) or "unknown",
        "venue_id": clean(row.get("venue_id")),
        "venue": clean(row.get("venue")),
        "city": clean(row.get("city")),
        "balls_per_over": number(
            row.get("balls_per_over")
        ) or 6
    }


issues = []
report_lines = [
    "BOWLING STYLE ANALYTICS VALIDATION REPORT",
    "=========================================",
    ""
]


# -------------------------------------------------
# CHECK 1: Venue bowling-style profiles
# -------------------------------------------------

print("Checking venue bowling-style profiles...")

expected_venue = defaultdict(lambda: {
    "matches": set(),
    "bowlers": set(),
    "innings": 0,
    "legal_balls": 0,
    "runs_conceded": 0,
    "wickets": 0,
    "dot_balls": 0
})

for row in read_csv(BOWLING_FILE):

    match_id = clean(row.get("match_id"))
    innings_number = number(row.get("innings_number"))

    venue = venue_by_innings.get(
        (match_id, innings_number)
    )

    if venue is None:
        continue

    player_id = clean(row.get("player_id")).lower()
    player_name = clean(row.get("player_name"))

    bowling_type = get_style(player_id, style_map)

    key = (
        venue["venue_key"],
        clean(row.get("match_type")) or "Unknown",
        clean(row.get("gender")) or "Unknown",
        bowling_type,
        venue["balls_per_over"]
    )

    stats = expected_venue[key]

    stats["matches"].add(match_id)
    stats["innings"] += 1

    stats["bowlers"].add(
        player_id if player_id else player_name.casefold()
    )

    stats["legal_balls"] += number(row.get("legal_balls"))
    stats["runs_conceded"] += number(row.get("runs_conceded"))
    stats["wickets"] += number(row.get("wickets"))
    stats["dot_balls"] += number(row.get("dot_balls"))


actual_venue = {}

for row in read_csv(VENUE_STYLE_FILE):

    key = (
        clean(row.get("venue_key")),
        clean(row.get("match_type")) or "Unknown",
        clean(row.get("gender")) or "Unknown",
        clean(row.get("bowling_type")) or "unknown",
        number(row.get("balls_per_over")) or 6
    )

    if key in actual_venue:

        issues.append({
            "validation": "venue_profiles",
            "issue": "duplicate_output_group",
            "group_key": str(key),
            "field": "",
            "expected": "",
            "actual": ""
        })

    actual_venue[key] = row


for key in set(expected_venue) | set(actual_venue):

    expected = expected_venue.get(key)
    actual = actual_venue.get(key)

    if expected is None or actual is None:

        issues.append({
            "validation": "venue_profiles",
            "issue": (
                "unexpected_output_group"
                if expected is None
                else "missing_output_group"
            ),
            "group_key": str(key),
            "field": "",
            "expected": "Present" if expected else "Absent",
            "actual": "Present" if actual else "Absent"
        })

        continue

    expected_metrics = {
        "matches": len(expected["matches"]),
        "innings": expected["innings"],
        "unique_bowlers": len(expected["bowlers"]),
        "legal_balls": expected["legal_balls"],
        "runs_conceded": expected["runs_conceded"],
        "wickets": expected["wickets"],
        "bowling_average": (
            round(
                expected["runs_conceded"] / expected["wickets"], 2
            )
            if expected["wickets"] else ""
        ),
        "economy_rate": (
            round(
                expected["runs_conceded"] * key[4]
                / expected["legal_balls"], 2
            )
            if expected["legal_balls"] else ""
        ),
        "bowling_strike_rate": (
            round(
                expected["legal_balls"] / expected["wickets"], 2
            )
            if expected["wickets"] else ""
        ),
        "wickets_per_100_balls": (
            round(
                expected["wickets"] * 100 / expected["legal_balls"], 2
            )
            if expected["legal_balls"] else ""
        ),
        "dot_ball_percentage": (
            round(
                expected["dot_balls"] * 100 / expected["legal_balls"], 2
            )
            if expected["legal_balls"] else ""
        )
    }

    for field, expected_value in expected_metrics.items():

        if not values_equal(
            expected_value,
            actual.get(field, "")
        ):

            issues.append({
                "validation": "venue_profiles",
                "issue": "metric_mismatch",
                "group_key": str(key),
                "field": field,
                "expected": expected_value,
                "actual": actual.get(field, "")
            })


venue_issue_count = len(issues)

report_lines.append(
    "CHECK 1 - VENUE BOWLING-STYLE PROFILES"
)

report_lines.append(
    f"Expected groups: {len(expected_venue)}"
)

report_lines.append(
    f"Generated groups: {len(actual_venue)}"
)

report_lines.append(
    "Result: " + (
        "PASS"
        if venue_issue_count == 0
        else f"REVIEW REQUIRED ({venue_issue_count} issues)"
    )
)

report_lines.append("")


# -------------------------------------------------
# CHECK 2: Independent player vs style calculation
# -------------------------------------------------

print("Recalculating player-versus-style statistics...")


def new_batter_stats():

    return {
        "matches": set(),
        "innings": set(),
        "bowlers": set(),
        "runs": 0,
        "balls_faced": 0,
        "fours": 0,
        "sixes": 0,
        "dot_balls": 0,
        "bowler_credited_dismissals": 0
    }


expected_batting = defaultdict(new_batter_stats)
expected_weather = defaultdict(new_batter_stats)

weather_by_match = {}

for row in read_csv(WEATHER_FILE):

    weather_by_match[clean(row.get("match_id"))] = row


weather_fields = {
    "temperature": "temperature_category",
    "humidity": "humidity_category",
    "precipitation": "precipitation_category",
    "wind": "wind_category"
}


delivery_count = 0
skipped_deliveries = 0

with DELIVERIES_FILE.open(
    "r", newline="", encoding="utf-8"
) as file:

    reader = csv.DictReader(file)

    if "is_super_over" not in (reader.fieldnames or []):
        raise ValueError("Delivery file is missing is_super_over.")

    for row in reader:

        delivery_count += 1

        if number(row.get("is_super_over")) == 1:
            continue

        match_id = clean(row.get("match_id"))
        innings_number = number(row.get("innings_number"))

        batter_name = clean(row.get("batter"))
        bowler_name = clean(row.get("bowler"))

        if not batter_name or not bowler_name:

            skipped_deliveries += 1
            continue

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

        identity = get_player_key(
            batter_id, batter_name
        )

        bowling_type = get_style(
            bowler_id, style_map
        )

        venue = venue_by_innings.get(
            (match_id, innings_number),
            {
                "venue_key": "unknown",
                "venue_id": "",
                "venue": "",
                "city": "",
                "balls_per_over": 6
            }
        )

        match_type = clean(
            row.get("match_type")
        ) or "Unknown"

        gender = clean(
            row.get("gender")
        ) or "Unknown"

        base_key = (
            identity,
            venue["venue_key"],
            match_type,
            gender,
            innings_number,
            bowling_type,
            venue["balls_per_over"]
        )

        update_batter_stats(
            expected_batting[base_key],
            row,
            match_id,
            innings_number,
            batter_name,
            bowler_id,
            bowler_name
        )

        weather = weather_by_match.get(match_id, {})

        for condition_type, field in weather_fields.items():

            category = clean(weather.get(field)) or "unavailable"

            weather_key = base_key + (
                condition_type,
                category
            )

            update_batter_stats(
                expected_weather[weather_key],
                row,
                match_id,
                innings_number,
                batter_name,
                bowler_id,
                bowler_name
            )

        if delivery_count % 1000000 == 0:
            print("Deliveries checked:", delivery_count)


print("Raw deliveries checked:", delivery_count)
print("Skipped deliveries:", skipped_deliveries)


# Read generated base and weather output
base_rows = read_csv(BATTER_STYLE_FILE)
weather_rows = read_csv(BATTER_WEATHER_FILE)

for path, rows in [
    (BATTER_STYLE_FILE, base_rows),
    (BATTER_WEATHER_FILE, weather_rows)
]:

    if not rows or "balls_per_over" not in rows[0]:
        raise ValueError(
            f"{path.name} is missing balls_per_over. "
            "Rerun analyse_player_vs_bowling_style.py."
        )


# Compare normal player-versus-style output
base_check = compare_grouped_table(
    "player_batting_vs_bowling_style",
    expected_batting,
    base_rows,
    weather=False
)

issues.extend(base_check["issues"])

report_lines += [
    "CHECK 2 - PLAYER VS BOWLING STYLE",
    f"Expected groups: {base_check['expected_groups']}",
    f"Generated groups: {base_check['actual_groups']}",
    "Result: " + (
        "PASS"
        if base_check["passed"]
        else f"REVIEW REQUIRED ({len(base_check['issues'])} issues)"
    ),
    ""
]


# Compare weather-specific player-vs-style output
weather_check = compare_grouped_table(
    "player_batting_vs_bowling_style_weather",
    expected_weather,
    weather_rows,
    weather=True
)

issues.extend(weather_check["issues"])

report_lines += [
    "CHECK 3 - PLAYER VS BOWLING STYLE + WEATHER",
    f"Expected groups: {weather_check['expected_groups']}",
    f"Generated groups: {weather_check['actual_groups']}",
    "Result: " + (
        "PASS"
        if weather_check["passed"]
        else f"REVIEW REQUIRED ({len(weather_check['issues'])} issues)"
    ),
    ""
]


# Final report
report_lines += [
    "FINAL RESULT",
    "============",
    f"Total validation issues: {len(issues)}",
    "Overall status: " + (
        "PASS"
        if not issues
        else "REVIEW REQUIRED"
    ),
    "",
    f"Mismatch details: {MISMATCH_FILE}"
]


save_mismatches(issues)

REPORT_FILE.write_text(
    "\n".join(report_lines),
    encoding="utf-8"
)


print("\nBOWLING STYLE OUTPUT VALIDATION COMPLETED")
print("=========================================")
print("Venue profiles:", "PASS" if venue_issue_count == 0 else "REVIEW REQUIRED")
print("Player versus style:", "PASS" if base_check["passed"] else "REVIEW REQUIRED")
print("Player versus style + weather:", "PASS" if weather_check["passed"] else "REVIEW REQUIRED")
print("Total validation issues:", len(issues))
print("Overall status:", "PASS" if not issues else "REVIEW REQUIRED")
print("Report:", REPORT_FILE)
print("Mismatch file:", MISMATCH_FILE)
