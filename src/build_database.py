
import csv
import re
import math
import sqlite3
from pathlib import Path
from itertools import chain
from datetime import datetime, timezone

DATA_DIR = Path("data/processed")
DATABASE_DIR = Path("database")

DATABASE_FILE = DATABASE_DIR / "cricket_analytics.db"

BATCH_SIZE = 5000
SAMPLE_SIZE = 1000

DATABASE_DIR.mkdir(parents=True, exist_ok=True)

if not DATA_DIR.exists():
    raise FileNotFoundError("Processed data folder not found.")

# Important CSV files we expect to have
REQUIRED_FILES = [
    "players.csv",
    "matches.csv",
    "match_players.csv",
    "deliveries_clean.csv",
    "player_batting_stats.csv",
    "player_bowling_stats.csv",
    "venues.csv",
    "venue_profiles.csv",
    "venue_locations.csv"
]

missing_files = [
    name for name in REQUIRED_FILES
    if not (DATA_DIR / name).exists()
]

if missing_files:
    raise FileNotFoundError(
        "Missing required CSV files: " + ", ".join(missing_files)
    )


def quote_identifier(name):

    return '"' + name.replace('"', '""') + '"'


def table_name(filename):

    name = Path(filename).stem.lower()

    name = re.sub(r"[^a-z0-9_]", "_", name)

    if name[0].isdigit():
        name = "table_" + name

    return name


# These columns represent identifiers or values that must remain text
TEXT_COLUMNS = {
    "id",
    "player_id",
    "cricinfo_id",
    "match_id",
    "venue_id",
    "venue_key",
    "player_key",
    "date",
    "match_date",
    "match_start_date",
    "match_end_date",
    "player_name",
    "full_name",
    "unique_name",
    "name",
    "venue",
    "city",
    "country",
    "team",
    "batting_team",
    "season",
    "event",
    "match_type",
    "gender",
    "overs",
    "overs_notation",
    "actual_delivery",
    "bowling_style",
    "batting_style",
    "bowling_type",
    "bowling_arm",
    "batting_hand",
    "playing_role",
    "wicket_kinds",
    "players_out",
    "extras_json",
    "wickets_json",
    "metadata_status",
    "metadata_source",
    "weather_source",
    "weather_status",
    "weather_coverage_status",
    "weather_window",
    "temperature_category",
    "humidity_category",
    "precipitation_category",
    "wind_category",
    "sample_size",
    "sample_status",
    "location_status",
    "location_precision",
    "lookup_query",
    "candidates_json",
    "interpretation",
    "spatial_resolution_note"
}


def infer_column_type(column, sample_rows):

    name = column.lower()

    if (
        name in TEXT_COLUMNS
        or name.endswith("_id")
        or name.endswith("_key")
        or name.endswith("_json")
        or name.endswith("_style")
        or name.endswith("_category")
        or name.endswith("_status")
        or name.endswith("_source")
    ):
        return "TEXT"

    values = [
        row.get(column, "").strip()
        for row in sample_rows
        if row.get(column, "").strip()
    ]

    if not values:
        return "TEXT"

    if all(re.fullmatch(r"[+-]?\d+", value) for value in values):
        return "INTEGER"

    try:

        for value in values:
            number = float(value)

            if not math.isfinite(number):
                return "TEXT"

        return "REAL"

    except ValueError:
        return "TEXT"


def convert_value(value, sql_type):

    if value is None:
        return None

    value = value.strip()

    if value == "":
        return None if sql_type != "TEXT" else ""

    if sql_type == "INTEGER":
        return int(value)

    if sql_type == "REAL":

        number = float(value)

        if not math.isfinite(number):
            return None

        return number

    return value


def create_table(connection, table, columns, types):

    definitions = []

    for column in columns:

        definitions.append(
            quote_identifier(column) + " " + types[column]
        )

    query = (
        "CREATE TABLE "
        + quote_identifier(table)
        + " ("
        + ", ".join(definitions)
        + ")"
    )

    connection.execute(query)


def import_csv(connection, path):

    table = table_name(path.name)

    with path.open(
        "r", newline="", encoding="utf-8-sig"
    ) as file:

        reader = csv.DictReader(file)

        columns = reader.fieldnames

        if not columns:
            print("Skipping empty CSV:", path.name)
            return 0

        sample_rows = []

        for _ in range(SAMPLE_SIZE):

            try:
                sample_rows.append(next(reader))
            except StopIteration:
                break

        types = {
            column: infer_column_type(column, sample_rows)
            for column in columns
        }

        create_table(
            connection,
            table,
            columns,
            types
        )

        quoted_columns = ", ".join(
            quote_identifier(column)
            for column in columns
        )

        placeholders = ", ".join(
            "?" for _ in columns
        )

        insert_query = (
            "INSERT INTO "
            + quote_identifier(table)
            + " ("
            + quoted_columns
            + ") VALUES ("
            + placeholders
            + ")"
        )

        batch = []
        total_rows = 0

        for row in chain(sample_rows, reader):

            converted = tuple(
                convert_value(row.get(column), types[column])
                for column in columns
            )

            batch.append(converted)

            if len(batch) >= BATCH_SIZE:

                connection.executemany(
                    insert_query,
                    batch
                )

                total_rows += len(batch)
                batch.clear()

        if batch:

            connection.executemany(
                insert_query,
                batch
            )

            total_rows += len(batch)

    return total_rows


# Build a fresh database so rerunning the script cannot duplicate rows.
# The existing database, if any, is preserved as a backup first.

backup_file = None

if DATABASE_FILE.exists():

    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d_%H%M%S")

    backup_file = DATABASE_DIR / (
        f"cricket_analytics_backup_{timestamp}.db"
    )

    DATABASE_FILE.replace(backup_file)

    print("Previous database backed up to:", backup_file)


csv_files = sorted(
    path for path in DATA_DIR.glob("*.csv")
    if path.name != "deliveries.csv"
)

if not csv_files:
    raise FileNotFoundError("No CSV files found in processed data folder.")

connection = sqlite3.connect(DATABASE_FILE)

load_results = []

try:

    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=NORMAL")

    # Import every available processed CSV
    print("\nIMPORTING CRICKET DATA")
    print("======================")

    for index, csv_file in enumerate(csv_files, start=1):

        print(
            f"\n[{index}/{len(csv_files)}] Importing {csv_file.name}"
        )

        rows = import_csv(
            connection,
            csv_file
        )

        load_results.append({
            "table": table_name(csv_file.name),
            "source": csv_file.name,
            "rows": rows
        })

        print("Rows imported:", rows)

    # Add indexes to common search columns
    print("\nCREATING DATABASE INDEXES")

    index_candidates = {
        "match_id",
        "player_id",
        "player_name",
        "venue_key",
        "bowling_type",
        "match_type",
        "gender"
    }

    tables = connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()

    for (table,) in tables:

        existing_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info("
                + quote_identifier(table)
                + ")"
            ).fetchall()
        }

        for column in index_candidates.intersection(existing_columns):

            index = f"idx_{table}_{column}"

            connection.execute(
                "CREATE INDEX "
                + quote_identifier(index)
                + " ON "
                + quote_identifier(table)
                + " ("
                + quote_identifier(column)
                + ")"
            )

    # Record imported files and row counts
    connection.execute("""
        CREATE TABLE pipeline_load_log (
            source_file TEXT,
            table_name TEXT,
            rows_imported INTEGER,
            loaded_at_utc TEXT
        )
    """)

    loaded_at = datetime.now(
        timezone.utc
    ).isoformat()

    connection.executemany(
        """
        INSERT INTO pipeline_load_log
        VALUES (?, ?, ?, ?)
        """,
        [
            (
                item["source"],
                item["table"],
                item["rows"],
                loaded_at
            )
            for item in load_results
        ]
    )

    connection.commit()

    integrity = connection.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0]

    if integrity != "ok":
        raise RuntimeError(
            "Database integrity check failed: " + integrity
        )

except Exception:

    connection.rollback()
    raise

finally:

    connection.close()


# Report the final database information
print("\nDATABASE BUILD COMPLETED")
print("=========================")

print("Database:", DATABASE_FILE)
print("CSV files imported:", len(load_results))

for item in load_results:
    print(
        item["table"],
        "->",
        item["rows"],
        "rows"
    )

print("Integrity check: OK")
print("Backup:", backup_file or "No previous database")
