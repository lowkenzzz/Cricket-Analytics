
import csv
import re
from pathlib import Path
from collections import Counter, defaultdict

DATA_DIR = Path("data/processed")
RAW_DIR = Path("data/raw/reference")
OUTPUT_DIR = Path("outputs")

PLAYERS_FILE = DATA_DIR / "players.csv"
SOURCE_FILE = RAW_DIR / "player_metadata_source.csv"
METADATA_FILE = DATA_DIR / "player_metadata.csv"
BOWLING_FILE = DATA_DIR / "player_bowling_innings.csv"

REPORT_FILE = OUTPUT_DIR / "bowling_style_audit.txt"
REVIEW_FILE = OUTPUT_DIR / "bowlers_needing_style_review.csv"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

required_files = [
    PLAYERS_FILE,
    SOURCE_FILE,
    METADATA_FILE,
    BOWLING_FILE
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

    value = str(value or "").strip()

    if value.casefold() in {
        "", "na", "nan", "none", "null", "n/a"
    }:
        return ""

    return value


def normalize_id(value):

    return clean(value).lower()


def normalize_name(value):

    return " ".join(clean(value).casefold().split())


def classify_bowling(style):

    style = normalize_name(style).replace("-", " ")
    style = re.sub(r"[^a-z ]", " ", style)
    style = " ".join(style.split())

    if not style:
        return "unknown"

    spin_terms = [
        "spin",
        "offbreak",
        "off break",
        "legbreak",
        "leg break",
        "orthodox",
        "chinaman",
        "googly",
        "wrist spin",
        "finger spin"
    ]

    pace_terms = [
        "fast",
        "medium",
        "seam",
        "pace"
    ]

    has_spin = any(term in style for term in spin_terms)
    has_pace = any(term in style for term in pace_terms)

    if has_spin and has_pace:
        return "mixed"

    if has_spin:
        return "spin"

    if has_pace:
        return "pace"

    return "unknown"


players = read_csv(PLAYERS_FILE)
source_rows = read_csv(SOURCE_FILE)
metadata_rows = read_csv(METADATA_FILE)
bowling_rows = read_csv(BOWLING_FILE)

# Check duplicate player identifiers in the external source
source_id_counts = Counter(
    normalize_id(row.get("cricsheet_id"))
    for row in source_rows
    if normalize_id(row.get("cricsheet_id"))
)

duplicate_source_ids = {
    key: value
    for key, value in source_id_counts.items()
    if value > 1
}

source_by_id = {}

for row in source_rows:

    player_id = normalize_id(row.get("cricsheet_id"))

    if player_id:
        source_by_id.setdefault(player_id, row)


# Check the project's player identifiers
project_id_counts = Counter(
    normalize_id(row.get("player_id"))
    for row in players
    if normalize_id(row.get("player_id"))
)

duplicate_project_ids = {
    key: value
    for key, value in project_id_counts.items()
    if value > 1
}

project_ids = set(project_id_counts)

source_ids = set(source_by_id)


# Load our generated player metadata
metadata_by_id = {}

for row in metadata_rows:

    player_id = normalize_id(row.get("player_id"))

    if player_id:
        metadata_by_id.setdefault(player_id, row)


# Check whether generated classifications match their original styles
classification_mismatches = []

classification_counts = Counter()

for row in metadata_rows:

    style = clean(row.get("bowling_style"))
    stored_type = clean(row.get("bowling_type")) or "unknown"

    expected_type = classify_bowling(style)

    classification_counts[stored_type] += 1

    if stored_type != expected_type:

        classification_mismatches.append({
            "player_id": clean(row.get("player_id")),
            "player_name": clean(row.get("player_name")),
            "bowling_style": style,
            "stored_type": stored_type,
            "expected_type": expected_type
        })


# Measure actual coverage across bowling innings
bowler_usage = {}

bowling_innings_by_type = Counter()
legal_balls_by_type = Counter()
wickets_by_type = Counter()

for row in bowling_rows:

    player_id = normalize_id(row.get("player_id"))
    player_name = clean(row.get("player_name"))

    if player_id:
        key = "id:" + player_id
    else:
        key = "name:" + normalize_name(player_name)

    metadata = metadata_by_id.get(player_id, {})

    bowling_style = clean(metadata.get("bowling_style"))

    bowling_type = (
        clean(metadata.get("bowling_type"))
        or "unknown"
    )

    if bowling_type not in {"pace", "spin", "mixed", "unknown"}:
        bowling_type = "unknown"

    if key not in bowler_usage:

        bowler_usage[key] = {
            "player_id": player_id,
            "player_name": player_name,
            "bowling_style": bowling_style,
            "bowling_type": bowling_type,
            "bowling_innings": 0,
            "legal_balls": 0,
            "wickets": 0,
            "review_reason": ""
        }

    usage = bowler_usage[key]

    usage["bowling_innings"] += 1
    usage["legal_balls"] += int(row["legal_balls"] or 0)
    usage["wickets"] += int(row["wickets"] or 0)

    if not player_id:

        usage["review_reason"] = "missing_player_id"

    elif player_id not in source_by_id:

        usage["review_reason"] = "not_found_in_source"

    elif not bowling_style:

        usage["review_reason"] = "source_has_no_bowling_style"

    elif classify_bowling(bowling_style) == "unknown":

        usage["review_reason"] = "unrecognised_bowling_style"

    elif bowling_type != classify_bowling(bowling_style):

        usage["review_reason"] = "classification_mismatch"

    bowling_innings_by_type[bowling_type] += 1
    legal_balls_by_type[bowling_type] += int(
        row["legal_balls"] or 0
    )
    wickets_by_type[bowling_type] += int(
        row["wickets"] or 0
    )


review_rows = [
    row
    for row in bowler_usage.values()
    if row["review_reason"]
]


review_columns = [
    "player_id",
    "player_name",
    "bowling_style",
    "bowling_type",
    "bowling_innings",
    "legal_balls",
    "wickets",
    "review_reason"
]

with REVIEW_FILE.open(
    "w", newline="", encoding="utf-8"
) as file:

    writer = csv.DictWriter(
        file,
        fieldnames=review_columns
    )

    writer.writeheader()
    writer.writerows(review_rows)


# Calculate coverage percentages
unique_project_ids = len(project_ids)

matched_ids = project_ids & source_ids

matched_with_style = sum(
    bool(clean(source_by_id[player_id].get("bowling_style")))
    for player_id in matched_ids
)

coverage = (
    matched_with_style * 100 / unique_project_ids
    if unique_project_ids else 0
)

bowling_innings_total = len(bowling_rows)
unique_bowlers = len(bowler_usage)

known_bowling_innings = sum(
    bowling_innings_by_type[style]
    for style in ["pace", "spin", "mixed"]
)

bowling_innings_coverage = (
    known_bowling_innings * 100 / bowling_innings_total
    if bowling_innings_total else 0
)


report = [
    "BOWLING STYLE AND PLAYER METADATA AUDIT",
    "=======================================",
    "",
    "SOURCE DATA:",
    f"Source metadata rows: {len(source_rows)}",
    f"Unique source player IDs: {len(source_ids)}",
    f"Duplicate source IDs: {len(duplicate_source_ids)}",
    "",
    "PROJECT PLAYER COVERAGE:",
    f"Project player records: {len(players)}",
    f"Project players with IDs: {unique_project_ids}",
    f"Matching source IDs: {len(matched_ids)}",
    f"Matching IDs with bowling styles: {matched_with_style}",
    f"Unmatched project IDs: {len(project_ids - source_ids)}",
    f"Players missing IDs: {sum(not normalize_id(row.get('player_id')) for row in players)}",
    f"Metadata classification mismatches: {len(classification_mismatches)}",
    f"Player bowling-style coverage: {coverage:.2f}%",
    "",
    "CLASSIFICATIONS IN PLAYER METADATA:"
]

for style, count in classification_counts.most_common():
    report.append(f"{style}: {count}")

report += [
    "",
    "ACTUAL BOWLING INNINGS COVERAGE:",
    f"Bowling innings records: {bowling_innings_total}",
    f"Unique bowlers: {unique_bowlers}",
    f"Bowling innings with identified style: {known_bowling_innings}",
    f"Bowling innings style coverage: {bowling_innings_coverage:.2f}%",
    "",
    "BOWLING INNINGS BY STYLE:"
]

for style in ["pace", "spin", "mixed", "unknown"]:

    report.append(
        f"{style}: "
        f"innings={bowling_innings_by_type[style]}, "
        f"legal_balls={legal_balls_by_type[style]}, "
        f"wickets={wickets_by_type[style]}"
    )

report += [
    "",
    "PLAYERS NEEDING MANUAL REVIEW:",
    f"Unique bowlers flagged: {len(review_rows)}",
    "",
    f"Review file: {REVIEW_FILE}",
    f"Classification report: {REPORT_FILE}"
]

REPORT_FILE.write_text(
    "\n".join(report),
    encoding="utf-8"
)

print("\nBOWLING STYLE AUDIT COMPLETED")
print("=============================")
print("Project players:", len(players))
print("Players matched to source:", len(matched_ids))
print("Players with bowling style:", matched_with_style)
print("Player style coverage:", f"{coverage:.2f}%")
print("Classification mismatches:", len(classification_mismatches))
print("Bowling innings:", bowling_innings_total)
print("Unique bowlers:", unique_bowlers)
print("Bowling innings style coverage:", f"{bowling_innings_coverage:.2f}%")
print("Players needing review:", len(review_rows))
print("Report:", REPORT_FILE)
print("Review CSV:", REVIEW_FILE)
