
import csv
from pathlib import Path
from urllib.parse import urlparse
from datetime import datetime
from collections import Counter

RAW_DIR = Path("data/raw/reference")
DATA_DIR = Path("data/processed")
OUTPUT_DIR = Path("outputs")

INPUT_FILE = RAW_DIR / "pitch_reports.csv"
MATCH_FILE = DATA_DIR / "matches.csv"
VENUE_FILE = DATA_DIR / "venues.csv"

CLEAN_FILE = DATA_DIR / "pitch_reports.csv"
REJECTED_FILE = DATA_DIR / "pitch_reports_rejected.csv"
REPORT_FILE = OUTPUT_DIR / "pitch_report_validation.txt"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

required_files = [
    INPUT_FILE,
    MATCH_FILE,
    VENUE_FILE
]

for path in required_files:

    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")


FIELDS = [
    "report_id",
    "match_id",
    "report_type",
    "grass_cover",
    "pitch_moisture",
    "pitch_quality",
    "outfield_conditions",
    "pace_assistance",
    "spin_assistance",
    "batting_conditions",
    "source_name",
    "source_url",
    "source_published_date",
    "accessed_date",
    "source_confidence",
    "notes"
]

CONDITIONS = {
    "grass_cover": {
        "barren", "normal", "green", "unknown"
    },
    "pitch_moisture": {
        "very_dry", "dry", "normal", "moist", "unknown"
    },
    "pitch_quality": {
        "normal", "delayed", "deteriorating",
        "slow", "low", "unknown"
    },
    "outfield_conditions": {
        "slow", "normal", "fast", "unknown"
    },
    "pace_assistance": {
        "low", "medium", "high", "unknown"
    },
    "spin_assistance": {
        "low", "medium", "high", "unknown"
    },
    "batting_conditions": {
        "difficult", "normal", "easy", "unknown"
    }
}

REPORT_TYPES = {
    "pre_match",
    "match_day",
    "post_match"
}

CONFIDENCE_TYPES = {
    "official_board",
    "official_tournament",
    "licensed_provider",
    "broadcaster",
    "reputable_media",
    "other"
}


def read_csv(path):

    with path.open(
        "r", newline="", encoding="utf-8-sig"
    ) as file:

        return list(csv.DictReader(file))


def valid_date(value):

    if not value:
        return False

    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except ValueError:
        return False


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


matches = {
    row["match_id"]: row
    for row in read_csv(MATCH_FILE)
}

venues = {
    row.get("venue_id", ""): row
    for row in read_csv(VENUE_FILE)
    if row.get("venue_id")
}

input_rows = read_csv(INPUT_FILE)

clean_rows = []
rejected_rows = []

seen_report_ids = set()
seen_match_ids = set()
error_counts = Counter()

for row in input_rows:

    row = {
        key: (value.strip() if value else "")
        for key, value in row.items()
    }

    errors = []

    report_id = row.get("report_id", "")
    match_id = row.get("match_id", "")

    # Check report identifier
    if not report_id:
        errors.append("missing_report_id")

    elif report_id in seen_report_ids:
        errors.append("duplicate_report_id")

    else:
        seen_report_ids.add(report_id)

    # Check whether the match exists
    match = matches.get(match_id)

    if not match:
        errors.append("unknown_match_id")

    elif match_id in seen_match_ids:
        errors.append("multiple_reports_for_same_match")

    else:
        seen_match_ids.add(match_id)

    # Check report type
    if row.get("report_type") not in REPORT_TYPES:
        errors.append("invalid_report_type")

    # Check pitch condition values
    for field, allowed_values in CONDITIONS.items():

        value = row.get(field, "").lower()

        if value not in allowed_values:
            errors.append("invalid_" + field)

    # Require at least one actual pitch observation
    observed = any(
        row.get(field, "").lower() not in {"", "unknown"}
        for field in CONDITIONS
    )

    if not observed:
        errors.append("no_actual_pitch_observations")

    # Check source information
    if not row.get("source_name"):
        errors.append("missing_source_name")

    url = row.get("source_url", "")

    parsed_url = urlparse(url)

    if parsed_url.scheme != "https" or not parsed_url.netloc:
        errors.append("invalid_source_url")

    if not valid_date(row.get("accessed_date", "")):
        errors.append("invalid_accessed_date")

    if (
        row.get("source_published_date")
        and not valid_date(row["source_published_date"])
    ):
        errors.append("invalid_source_published_date")

    if row.get("source_confidence") not in CONFIDENCE_TYPES:
        errors.append("invalid_source_confidence")

    # Add verified match and venue information
    if match and not errors:

        venue_id = match.get("venue_id", "")
        venue = venues.get(venue_id, {})

        if venue:
            venue_key = venue.get("venue_key", "")
        else:
            venue_key = "name:" + " ".join(
                match.get("venue", "").casefold().split()
            )

        output = {
            **row,
            "venue_id": venue_id,
            "venue_key": venue_key,
            "venue": match.get("venue", ""),
            "city": match.get("city", ""),
            "match_date": match.get("date", ""),
            "match_type": match.get("match_type", ""),
            "gender": match.get("gender", "")
        }

        clean_rows.append(output)

    else:

        if errors:

            rejected = {
                **row,
                "rejection_reason": "|".join(sorted(set(errors)))
            }

            rejected_rows.append(rejected)

            for error in set(errors):
                error_counts[error] += 1


OUTPUT_COLUMNS = [
    "report_id",
    "match_id",
    "venue_id",
    "venue_key",
    "venue",
    "city",
    "match_date",
    "match_type",
    "gender",
    "report_type",
    "grass_cover",
    "pitch_moisture",
    "pitch_quality",
    "outfield_conditions",
    "pace_assistance",
    "spin_assistance",
    "batting_conditions",
    "source_name",
    "source_url",
    "source_published_date",
    "accessed_date",
    "source_confidence",
    "notes"
]

save_csv(
    CLEAN_FILE,
    OUTPUT_COLUMNS,
    clean_rows
)

save_csv(
    REJECTED_FILE,
    FIELDS + ["rejection_reason"],
    rejected_rows
)

report = [
    "PITCH REPORT VALIDATION REPORT",
    "==============================",
    f"Input reports: {len(input_rows)}",
    f"Accepted reports: {len(clean_rows)}",
    f"Rejected reports: {len(rejected_rows)}",
    "",
    "REJECTION REASONS:"
]

if error_counts:

    for reason, count in error_counts.most_common():
        report.append(f"{reason}: {count}")

else:
    report.append("No validation errors.")

report += [
    "",
    f"Processed file: {CLEAN_FILE}",
    f"Rejected file: {REJECTED_FILE}"
]

REPORT_FILE.write_text(
    "\n".join(report),
    encoding="utf-8"
)

print("\nPITCH REPORT VALIDATION COMPLETED")
print("=================================")
print("Input reports:", len(input_rows))
print("Accepted reports:", len(clean_rows))
print("Rejected reports:", len(rejected_rows))
print("Report:", REPORT_FILE)
print("Processed data:", CLEAN_FILE)
