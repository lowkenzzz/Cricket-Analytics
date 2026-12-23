
import csv
from pathlib import Path
from collections import Counter

DATA_DIR = Path("data/processed")
RAW_DIR = Path("data/raw/reference")
OUTPUT_DIR = Path("outputs")

PLAYERS_FILE = DATA_DIR / "players.csv"
SOURCE_FILE = RAW_DIR / "player_metadata_source.csv"

OUTPUT_FILE = DATA_DIR / "player_metadata.csv"
REPORT_FILE = OUTPUT_DIR / "player_metadata_report.txt"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

required_files = [PLAYERS_FILE, SOURCE_FILE]

for path in required_files:
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")


def clean(value):

    value = str(value or "").strip()

    if value.casefold() in {"", "na", "nan", "none", "null", "n/a"}:
        return ""

    return value


def normalize(value):

    return " ".join(clean(value).casefold().split())


def classify_bowling(style):

    style = normalize(style).replace("-", " ")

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


def classify_bowling_arm(style):

    style = normalize(style).replace("-", " ")

    has_left = "left arm" in style
    has_right = "right arm" in style

    if has_left and has_right:
        return "mixed"

    if has_left:
        return "left"

    if has_right:
        return "right"

    return "unknown"


def classify_batting_hand(style):

    style = normalize(style)

    if "left" in style:
        return "left"

    if "right" in style:
        return "right"

    return "unknown"


# Load source metadata using Cricsheet IDs
source_by_id = {}

with SOURCE_FILE.open(
    "r", newline="", encoding="utf-8-sig"
) as file:

    reader = csv.DictReader(file)

    for row in reader:

        cricsheet_id = clean(
            row.get("cricsheet_id")
        ).lower()

        if cricsheet_id:
            source_by_id.setdefault(cricsheet_id, row)


# Read our own player list
with PLAYERS_FILE.open(
    "r", newline="", encoding="utf-8"
) as file:

    players = list(csv.DictReader(file))


columns = [
    "player_id",
    "player_name",
    "full_name",
    "country",
    "date_of_birth",
    "birthplace",
    "cricinfo_id",
    "batting_style",
    "batting_hand",
    "bowling_style",
    "bowling_type",
    "bowling_arm",
    "playing_role",
    "metadata_status",
    "metadata_source",
    "metadata_snapshot_date"
]

rows = []
status_counts = Counter()
style_counts = Counter()

for player in players:

    player_id = clean(player.get("player_id")).lower()
    player_name = clean(player.get("player_name"))

    source = source_by_id.get(player_id, {})

    bowling_style = clean(source.get("bowling_style"))
    batting_style = clean(source.get("batting_style"))

    if source:

        status = (
            "matched_with_bowling_style"
            if bowling_style
            else "matched_without_bowling_style"
        )

    elif player_id:

        status = "not_found_in_metadata_source"

    else:

        status = "missing_cricsheet_id"

    bowling_type = classify_bowling(bowling_style)

    row = {
        "player_id": player_id,
        "player_name": player_name,
        "full_name": clean(source.get("full_name")),
        "country": clean(source.get("country")),
        "date_of_birth": clean(source.get("dob")),
        "birthplace": clean(source.get("birthplace")),
        "cricinfo_id": clean(source.get("cricinfo_id")),
        "batting_style": batting_style,
        "batting_hand": classify_batting_hand(batting_style),
        "bowling_style": bowling_style,
        "bowling_type": bowling_type,
        "bowling_arm": classify_bowling_arm(bowling_style),
        "playing_role": clean(source.get("playing_role")),
        "metadata_status": status,
        "metadata_source": (
            "cricketdata_player_meta"
            if source else ""
        ),
        "metadata_snapshot_date": (
            "2025-03-24" if source else ""
        )
    }

    rows.append(row)

    status_counts[status] += 1

    if bowling_style:
        style_counts[bowling_type] += 1


with OUTPUT_FILE.open(
    "w", newline="", encoding="utf-8"
) as file:

    writer = csv.DictWriter(
        file,
        fieldnames=columns
    )

    writer.writeheader()
    writer.writerows(rows)


report = [
    "PLAYER METADATA ENRICHMENT REPORT",
    "=================================",
    f"Players in our dataset: {len(rows)}",
    "",
    "METADATA MATCH STATUS:"
]

for status, count in status_counts.most_common():
    report.append(f"{status}: {count}")

report.append("")
report.append("BOWLING STYLE CLASSIFICATION:")

for style, count in style_counts.most_common():
    report.append(f"{style}: {count}")

report.append("")
report.append(f"Output: {OUTPUT_FILE}")
report.append("Source: cricketdata player_meta")
report.append("Metadata snapshot: 2025-03-24")

REPORT_FILE.write_text(
    "\n".join(report),
    encoding="utf-8"
)

print("\nPLAYER METADATA ENRICHMENT COMPLETED")
print("====================================")
print("Total project players:", len(rows))
print("Players with sourced bowling styles:",
      sum(1 for row in rows if row["bowling_style"]))
print("Pace bowlers:", style_counts["pace"])
print("Spin bowlers:", style_counts["spin"])
print("Mixed styles:", style_counts["mixed"])
print("Unknown styles:", style_counts["unknown"])
print("Output:", OUTPUT_FILE)
print("Report:", REPORT_FILE)
