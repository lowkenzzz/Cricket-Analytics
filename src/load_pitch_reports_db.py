
import csv
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

INPUT_FILE = ROOT / "data/processed/pitch_reports.csv"
DATABASE_FILE = ROOT / "database/cricket_analytics.db"

COLUMNS = [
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

if not INPUT_FILE.exists():
    raise FileNotFoundError("Validated pitch reports CSV not found.")

if not DATABASE_FILE.exists():
    raise FileNotFoundError("SQLite database not found.")

with INPUT_FILE.open(
    "r", newline="", encoding="utf-8-sig"
) as file:

    reader = csv.DictReader(file)

    if reader.fieldnames != COLUMNS:
        raise ValueError(
            "Pitch report CSV columns do not match the expected schema."
        )

    rows = []

    for row in reader:

        rows.append(tuple(
            row.get(column, "")
            for column in COLUMNS
        ))


connection = sqlite3.connect(DATABASE_FILE)

try:

    connection.execute("BEGIN")

    definitions = []

    for column in COLUMNS:

        if column == "report_id":
            definitions.append('"report_id" TEXT PRIMARY KEY')

        elif column == "match_id":
            definitions.append('"match_id" TEXT NOT NULL UNIQUE')

        else:
            definitions.append(f'"{column}" TEXT')

    connection.execute(
        "CREATE TABLE IF NOT EXISTS pitch_reports ("
        + ", ".join(definitions)
        + ")"
    )

    connection.execute("DELETE FROM pitch_reports")

    placeholders = ", ".join("?" for _ in COLUMNS)

    column_names = ", ".join(
        f'"{column}"' for column in COLUMNS
    )

    query = (
        f"INSERT INTO pitch_reports ({column_names}) "
        f"VALUES ({placeholders})"
    )

    connection.executemany(query, rows)

    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_pitch_reports_match_id
        ON pitch_reports(match_id)
    """)

    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_pitch_reports_venue_key
        ON pitch_reports(venue_key)
    """)

    connection.commit()

    count = connection.execute(
        "SELECT COUNT(*) FROM pitch_reports"
    ).fetchone()[0]

    print("\nPITCH REPORT DATABASE IMPORT COMPLETED")
    print("======================================")
    print("Records imported:", count)
    print("Database:", DATABASE_FILE)

except Exception:

    connection.rollback()
    raise

finally:

    connection.close()
