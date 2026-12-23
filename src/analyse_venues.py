
import csv
import json
from pathlib import Path
from collections import defaultdict, Counter
from statistics import median

RAW_DIR = Path("data/raw/all_matches")
DATA_DIR = Path("data/processed")

DELIVERIES_FILE = DATA_DIR / "deliveries_clean.csv"

VENUES_FILE = DATA_DIR / "venues.csv"
INNINGS_FILE = DATA_DIR / "venue_innings.csv"
PROFILES_FILE = DATA_DIR / "venue_profiles.csv"

DATA_DIR.mkdir(parents=True, exist_ok=True)

if not RAW_DIR.exists():
    raise FileNotFoundError("Raw match folder not found.")

if not DELIVERIES_FILE.exists():
    raise FileNotFoundError("Run data validation first.")

# Load match and venue information from original JSON files
match_metadata = {}
invalid_match_files = 0

print("Reading original match information...")

for match_file in RAW_DIR.glob("*.json"):

    try:
        with match_file.open("r", encoding="utf-8") as file:
            match = json.load(file)

        info = match.get("info", {}) or {}
        registry = info.get("registry", {}) or {}
        venue_registry = registry.get("venues", {}) or {}

        venue = info.get("venue", "") or ""
        venue_id = venue_registry.get(venue, "")

        balls_per_over = info.get("balls_per_over", 6)

        try:
            balls_per_over = int(balls_per_over)
            if balls_per_over <= 0:
                balls_per_over = 6
        except (ValueError, TypeError):
            balls_per_over = 6

        dates = info.get("dates", []) or []

        penalties = []

        for innings in match.get("innings", []) or []:
            penalty = innings.get("penalty_runs", {}) or {}

            penalties.append({
                "pre": int(penalty.get("pre", 0)),
                "post": int(penalty.get("post", 0))
            })

        match_metadata[match_file.stem] = {
            "date": dates[0] if dates else "",
            "venue": venue,
            "venue_id": venue_id,
            "city": info.get("city", ""),
            "match_type": info.get("match_type", "") or "Unknown",
            "gender": info.get("gender", "") or "Unknown",
            "season": info.get("season", ""),
            "balls_per_over": balls_per_over,
            "innings_penalties": penalties
        }

    except (json.JSONDecodeError, OSError, TypeError, ValueError):
        invalid_match_files += 1

print("Match records loaded:", len(match_metadata))
print("Invalid match files:", invalid_match_files)


def get_venue_key(venue_id, venue_name):

    if venue_id:
        return "id:" + venue_id

    clean_name = " ".join((venue_name or "").casefold().split())

    return "name:" + clean_name


# Read the ball-by-ball records and combine them into innings
innings_data = {}
missing_match_metadata = 0

print("\nCalculating innings statistics...")

with DELIVERIES_FILE.open("r", newline="", encoding="utf-8") as file:

    reader = csv.DictReader(file)

    for row in reader:

        match_id = row["match_id"]

        if int(row.get("is_super_over") or 0) == 1:
            continue

        metadata = match_metadata.get(match_id)

        if metadata is None:
            missing_match_metadata += 1
            continue

        innings_number = int(row["innings_number"])
        key = (match_id, innings_number)

        if key not in innings_data:

            penalties = metadata["innings_penalties"]

            penalty_info = (
                penalties[innings_number - 1]
                if innings_number <= len(penalties)
                else {"pre": 0, "post": 0}
            )

            innings_data[key] = {
                "match_id": match_id,
                "date": metadata["date"],
                "venue": metadata["venue"],
                "venue_id": metadata["venue_id"],
                "venue_key": get_venue_key(
                    metadata["venue_id"], metadata["venue"]
                ),
                "city": metadata["city"],
                "match_type": metadata["match_type"],
                "gender": metadata["gender"],
                "season": metadata["season"],
                "balls_per_over": metadata["balls_per_over"],
                "innings_number": innings_number,
                "batting_team": row.get("batting_team", ""),
                "delivery_runs": 0,
                "batter_runs": 0,
                "extra_runs": 0,
                "penalty_runs_pre": penalty_info["pre"],
                "penalty_runs_post": penalty_info["post"],
                "legal_balls": 0,
                "wickets_lost": 0,
                "deliveries": 0,
                "fours": 0,
                "sixes": 0,
                "dot_balls": 0,
                "batters": set(),
                "bowlers": set()
            }

        record = innings_data[key]

        total_runs = int(row["total_runs"])
        batter_runs = int(row["batter_runs"])
        extra_runs = int(row["extra_runs"])
        legal_delivery = int(row["is_legal_delivery"])
        non_boundary = int(row["non_boundary"])

        record["delivery_runs"] += total_runs
        record["batter_runs"] += batter_runs
        record["extra_runs"] += extra_runs
        record["legal_balls"] += legal_delivery
        record["deliveries"] += 1

        if batter_runs == 4 and non_boundary == 0:
            record["fours"] += 1

        if batter_runs == 6 and non_boundary == 0:
            record["sixes"] += 1

        if legal_delivery == 1 and total_runs == 0:
            record["dot_balls"] += 1

        if row.get("batter"):
            record["batters"].add(row["batter"])

        if row.get("bowler"):
            record["bowlers"].add(row["bowler"])

        # Count wickets lost, excluding retired hurt and retired not out
        wickets = json.loads(row.get("wickets_json") or "[]")

        for wicket in wickets:

            kind = wicket.get("kind", "").strip().lower()

            if kind not in {"retired hurt", "retired not out"}:
                record["wickets_lost"] += 1


# Prepare individual innings output
innings_rows = []

for record in innings_data.values():

    total_runs = (
        record["delivery_runs"]
        + record["penalty_runs_pre"]
        + record["penalty_runs_post"]
    )

    balls = record["legal_balls"]
    balls_per_over = record["balls_per_over"]

    overs = f"{balls // balls_per_over}.{balls % balls_per_over}"

    run_rate = (
        total_runs * balls_per_over / balls
        if balls else 0
    )

    dot_percentage = (
        record["dot_balls"] * 100 / balls
        if balls else 0
    )

    innings_rows.append({
        "match_id": record["match_id"],
        "date": record["date"],
        "venue_id": record["venue_id"],
        "venue_key": record["venue_key"],
        "venue": record["venue"],
        "city": record["city"],
        "match_type": record["match_type"],
        "gender": record["gender"],
        "season": record["season"],
        "innings_number": record["innings_number"],
        "batting_team": record["batting_team"],
        "balls_per_over": balls_per_over,
        "total_runs": total_runs,
        "delivery_runs": record["delivery_runs"],
        "batter_runs": record["batter_runs"],
        "extra_runs": record["extra_runs"],
        "penalty_runs_pre": record["penalty_runs_pre"],
        "penalty_runs_post": record["penalty_runs_post"],
        "legal_balls": balls,
        "overs": overs,
        "wickets_lost": record["wickets_lost"],
        "run_rate": round(run_rate, 2),
        "fours": record["fours"],
        "sixes": record["sixes"],
        "boundaries": record["fours"] + record["sixes"],
        "dot_balls": record["dot_balls"],
        "dot_ball_percentage": round(dot_percentage, 2),
        "unique_batters": len(record["batters"]),
        "unique_bowlers": len(record["bowlers"])
    })


# Group innings by venue, format, gender and innings number
profiles = defaultdict(lambda: {
    "matches": set(),
    "scores": [],
    "wickets": [],
    "boundaries": [],
    "total_runs": 0,
    "legal_balls": 0,
    "dot_balls": 0,
    "balls_per_over": 6
})

venue_catalog = {}

for row in innings_rows:

    key = (
        row["venue_key"],
        row["match_type"],
        row["gender"],
        row["innings_number"],
        row["balls_per_over"]
    )

    profile = profiles[key]

    profile["matches"].add(row["match_id"])
    profile["scores"].append(row["total_runs"])
    profile["wickets"].append(row["wickets_lost"])
    profile["boundaries"].append(row["boundaries"])
    profile["total_runs"] += row["total_runs"]
    profile["legal_balls"] += row["legal_balls"]
    profile["dot_balls"] += row["dot_balls"]
    profile["balls_per_over"] = row["balls_per_over"]

    venue_key = row["venue_key"]

    if venue_key not in venue_catalog:
        venue_catalog[venue_key] = {
            "venue_id": row["venue_id"],
            "venue_key": venue_key,
            "names": Counter(),
            "cities": Counter(),
            "matches": set(),
            "formats": set(),
            "genders": set(),
            "innings_count": 0
        }

    venue = venue_catalog[venue_key]

    venue["names"][row["venue"]] += 1
    venue["cities"][row["city"]] += 1
    venue["matches"].add(row["match_id"])
    venue["formats"].add(row["match_type"])
    venue["genders"].add(row["gender"])
    venue["innings_count"] += 1


# Create venue profile rows
profile_rows = []

for key, profile in profiles.items():

    venue_key, match_type, gender, innings_number, balls_per_over = key

    scores = profile["scores"]
    wickets = profile["wickets"]
    boundaries = profile["boundaries"]

    match_count = len(profile["matches"])
    innings_count = len(scores)

    combined_run_rate = (
        profile["total_runs"] * balls_per_over / profile["legal_balls"]
        if profile["legal_balls"] else 0
    )

    dot_percentage = (
        profile["dot_balls"] * 100 / profile["legal_balls"]
        if profile["legal_balls"] else 0
    )

    sample_size = (
        "low" if match_count < 5
        else "medium" if match_count < 20
        else "larger"
    )

    venue_info = venue_catalog[venue_key]

    profile_rows.append({
        "venue_id": venue_info["venue_id"],
        "venue_key": venue_key,
        "venue": venue_info["names"].most_common(1)[0][0],
        "city": venue_info["cities"].most_common(1)[0][0],
        "match_type": match_type,
        "gender": gender,
        "innings_number": innings_number,
        "balls_per_over": balls_per_over,
        "match_count": match_count,
        "innings_count": innings_count,
        "average_score": round(sum(scores) / innings_count, 2),
        "median_score": median(scores),
        "average_wickets_lost": round(sum(wickets) / innings_count, 2),
        "average_boundaries": round(sum(boundaries) / innings_count, 2),
        "average_run_rate": round(combined_run_rate, 2),
        "dot_ball_percentage": round(dot_percentage, 2),
        "sample_size": sample_size
    })


# Create unique venue catalogue
venue_rows = []

for venue in venue_catalog.values():

    name = (
        venue["names"].most_common(1)[0][0]
        if venue["names"] else ""
    )

    city = (
        venue["cities"].most_common(1)[0][0]
        if venue["cities"] else ""
    )

    venue_rows.append({
        "venue_id": venue["venue_id"],
        "venue_key": venue["venue_key"],
        "venue": name,
        "city": city,
        "match_count": len(venue["matches"]),
        "innings_count": venue["innings_count"],
        "match_types": "|".join(sorted(venue["formats"])),
        "genders": "|".join(sorted(venue["genders"]))
    })


def save_csv(filename, columns, rows):

    path = DATA_DIR / filename

    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    print("Created:", path)


save_csv(
    "venue_innings.csv",
    [
        "match_id", "date", "venue_id", "venue_key", "venue",
        "city", "match_type", "gender", "season", "innings_number",
        "batting_team", "balls_per_over", "total_runs", "delivery_runs",
        "batter_runs", "extra_runs", "penalty_runs_pre", "penalty_runs_post",
        "legal_balls", "overs", "wickets_lost", "run_rate", "fours",
        "sixes", "boundaries", "dot_balls", "dot_ball_percentage",
        "unique_batters", "unique_bowlers"
    ],
    innings_rows
)

save_csv(
    "venue_profiles.csv",
    [
        "venue_id", "venue_key", "venue", "city", "match_type",
        "gender", "innings_number", "balls_per_over", "match_count",
        "innings_count", "average_score", "median_score",
        "average_wickets_lost", "average_boundaries", "average_run_rate",
        "dot_ball_percentage", "sample_size"
    ],
    profile_rows
)

save_csv(
    "venues.csv",
    [
        "venue_id", "venue_key", "venue", "city",
        "match_count", "innings_count", "match_types", "genders"
    ],
    venue_rows
)

print("\nVENUE ANALYSIS COMPLETED")
print("========================")
print("Matches loaded:", len(match_metadata))
print("Individual innings:", len(innings_rows))
print("Unique venues:", len(venue_rows))
print("Venue profiles:", len(profile_rows))
print("Deliveries without match metadata:", missing_match_metadata)
print("Files saved in:", DATA_DIR)
