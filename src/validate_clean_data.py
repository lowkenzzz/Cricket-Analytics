
import csv
import json
from pathlib import Path
from collections import Counter

DATA_DIR = Path("data/processed")
OUTPUT_DIR = Path("outputs")

INPUT_FILE = DATA_DIR / "deliveries.csv"
MATCH_FILE = DATA_DIR / "matches.csv"
PLAYER_MATCH_FILE = DATA_DIR / "match_players.csv"

CLEAN_FILE = DATA_DIR / "deliveries_clean.csv"
REJECTED_FILE = DATA_DIR / "deliveries_rejected.csv"
REPORT_FILE = OUTPUT_DIR / "validation_report.txt"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

if not INPUT_FILE.exists():
    raise FileNotFoundError("deliveries.csv not found. Run extraction first.")

if not MATCH_FILE.exists():
    raise FileNotFoundError("matches.csv not found. Run extraction first.")

# Load valid match IDs
match_ids = set()

with MATCH_FILE.open("r", newline="", encoding="utf-8") as file:
    reader = csv.DictReader(file)

    for row in reader:
        if row.get("match_id"):
            match_ids.add(row["match_id"].strip())

# Load player appearances for reference checking
player_appearances = set()

if PLAYER_MATCH_FILE.exists():
    with PLAYER_MATCH_FILE.open("r", newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)

        for row in reader:
            player_appearances.add((
                row.get("match_id", "").strip(),
                row.get("player_name", "").strip()
            ))

numeric_fields = [
    "innings_number",
    "over_number",
    "delivery_sequence_in_over",
    "batter_runs",
    "extra_runs",
    "total_runs",
    "wide_runs",
    "noball_runs",
    "bye_runs",
    "legbye_runs",
    "penalty_runs",
    "is_legal_delivery",
    "wicket_count"
]

run_fields = [
    "batter_runs",
    "extra_runs",
    "total_runs",
    "wide_runs",
    "noball_runs",
    "bye_runs",
    "legbye_runs",
    "penalty_runs"
]

required_fields = [
    "match_id",
    "innings_number",
    "over_number",
    "delivery_sequence_in_over",
    "batter",
    "non_striker",
    "bowler"
]

total_rows = 0
kept_rows = 0
rejected_rows = 0
player_reference_warnings = 0
duplicate_keys = set()
seen_keys = set()
error_counts = Counter()

with INPUT_FILE.open("r", newline="", encoding="utf-8") as source, \
     CLEAN_FILE.open("w", newline="", encoding="utf-8") as clean, \
     REJECTED_FILE.open("w", newline="", encoding="utf-8") as rejected:

    reader = csv.DictReader(source)

    if reader.fieldnames is None:
        raise ValueError("deliveries.csv has no header.")

    required_columns = set(required_fields + numeric_fields + [
        "extras_json", "wickets_json"
    ])

    missing_columns = required_columns - set(reader.fieldnames)

    if missing_columns:
        raise ValueError(f"Missing CSV columns: {sorted(missing_columns)}")

    clean_writer = csv.DictWriter(
        clean,
        fieldnames=reader.fieldnames
    )
    clean_writer.writeheader()

    rejected_writer = csv.DictWriter(
        rejected,
        fieldnames=reader.fieldnames + ["rejection_reason"]
    )
    rejected_writer.writeheader()

    for row in reader:

        total_rows += 1
        row = {
            key: (value.strip() if value else "")
            for key, value in row.items()
        }

        reasons = []

        # Check essential fields
        for field in required_fields:
            if not row.get(field):
                reasons.append("missing_" + field)

        # Check whether match exists
        if row.get("match_id") and row["match_id"] not in match_ids:
            reasons.append("unknown_match_id")

        # Check duplicate delivery identifiers
        key_fields = [
            "match_id",
            "innings_number",
            "over_number",
            "delivery_sequence_in_over"
        ]

        if all(row.get(field) for field in key_fields):
            delivery_key = "|".join(row[field] for field in key_fields)

            if delivery_key in seen_keys:
                reasons.append("duplicate_delivery")
                duplicate_keys.add(delivery_key)
            else:
                seen_keys.add(delivery_key)

        # Check numeric values
        numbers = {}

        for field in numeric_fields:
            try:
                numbers[field] = int(row[field])
            except (ValueError, TypeError):
                reasons.append("invalid_number_" + field)

        # Check for negative values
        for field in run_fields:
            if field in numbers and numbers[field] < 0:
                reasons.append("negative_" + field)

        for field in [
            "innings_number",
            "over_number",
            "delivery_sequence_in_over",
            "wicket_count"
        ]:
            if field in numbers and numbers[field] < 0:
                reasons.append("negative_" + field)

        # Check total runs calculation
        if all(field in numbers for field in [
            "batter_runs",
            "extra_runs",
            "total_runs"
        ]):
            expected_total = numbers["batter_runs"] + numbers["extra_runs"]

            if numbers["total_runs"] != expected_total:
                reasons.append("incorrect_total_runs")

        # Check extras against detailed extras JSON
        try:
            extras = json.loads(row["extras_json"])

            if not isinstance(extras, dict):
                raise ValueError()

            if any(
                not isinstance(value, int) or value < 0
                for value in extras.values()
            ):
                raise ValueError()

            if "extra_runs" in numbers:
                if sum(extras.values()) != numbers["extra_runs"]:
                    reasons.append("extras_total_mismatch")

        except (json.JSONDecodeError, ValueError, TypeError):
            reasons.append("invalid_extras_json")

        # Check wicket records
        try:
            wickets = json.loads(row["wickets_json"])

            if not isinstance(wickets, list):
                raise ValueError()

            if "wicket_count" in numbers:
                if len(wickets) != numbers["wicket_count"]:
                    reasons.append("wicket_count_mismatch")

        except (json.JSONDecodeError, ValueError, TypeError):
            reasons.append("invalid_wickets_json")

        # Check legal delivery calculation
        if all(field in numbers for field in [
            "wide_runs",
            "noball_runs",
            "is_legal_delivery"
        ]):
            expected_legal = int(
                numbers["wide_runs"] == 0 and
                numbers["noball_runs"] == 0
            )

            if numbers["is_legal_delivery"] != expected_legal:
                reasons.append("incorrect_legal_delivery")

        # Check player references; warnings do not automatically reject rows
        players = [
            row.get("batter", ""),
            row.get("non_striker", ""),
            row.get("bowler", "")
        ]

        if player_appearances:
            if any(
                (row.get("match_id", ""), player) not in player_appearances
                for player in players if player
            ):
                player_reference_warnings += 1

        # Write valid or rejected record
        if reasons:
            rejected_rows += 1

            for reason in set(reasons):
                error_counts[reason] += 1

            row["rejection_reason"] = "|".join(sorted(set(reasons)))
            rejected_writer.writerow(row)

        else:
            kept_rows += 1
            clean_writer.writerow(row)

# Create validation report
report = [
    "CRICKET DATA VALIDATION REPORT",
    "================================",
    f"Total input deliveries: {total_rows}",
    f"Valid deliveries: {kept_rows}",
    f"Rejected deliveries: {rejected_rows}",
    f"Duplicate delivery keys: {len(duplicate_keys)}",
    f"Player reference warnings: {player_reference_warnings}",
    "",
    "REJECTION REASONS:"
]

if error_counts:
    for reason, count in error_counts.most_common():
        report.append(f"{reason}: {count}")
else:
    report.append("No validation errors found.")

report.append("")
report.append(f"Clean data: {CLEAN_FILE}")
report.append(f"Rejected data: {REJECTED_FILE}")

REPORT_FILE.write_text("\n".join(report), encoding="utf-8")

print("\nVALIDATION COMPLETED")
print("====================")
print("Total deliveries:", total_rows)
print("Valid deliveries:", kept_rows)
print("Rejected deliveries:", rejected_rows)
print("Duplicate delivery keys:", len(duplicate_keys))
print("Player reference warnings:", player_reference_warnings)
print("Clean data:", CLEAN_FILE)
print("Rejected data:", REJECTED_FILE)
print("Report:", REPORT_FILE)
