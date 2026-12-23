
import argparse
import subprocess
import sys
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
DATABASE = ROOT / "database" / "cricket_analytics.db"

parser = argparse.ArgumentParser(
    description="Cricket Analytics Data Pipeline"
)

parser.add_argument(
    "--skip-download",
    action="store_true"
)

parser.add_argument(
    "--skip-weather",
    action="store_true"
)

parser.add_argument(
    "--skip-metadata-download",
    action="store_true"
)

parser.add_argument(
    "--database-only",
    action="store_true"
)

args = parser.parse_args()


steps = [
    ("Download cricket data", "download_data.py", not args.skip_download),
    ("Extract players and matches", "extract_basic_data.py", True),
    ("Extract deliveries", "extract_deliveries.py", True),
    ("Validate and clean deliveries", "validate_clean_data.py", True),
    ("Calculate player statistics", "calculate_player_stats.py", True),
    ("Analyse venues", "analyse_venues.py", True),
    ("Calculate player venue statistics", "calculate_player_venue_stats.py", True),

    ("Prepare venue locations", "prepare_venue_locations.py", not args.skip_weather),
    ("Fetch historical weather", "fetch_weather.py", not args.skip_weather),
    ("Analyse match weather", "analyse_match_weather.py", not args.skip_weather),
    ("Analyse player conditions", "analyse_player_conditions.py", not args.skip_weather),

    ("Download player metadata", "download_player_metadata.py", not args.skip_metadata_download),
    ("Prepare player styles", "prepare_player_styles.py", True),
    ("Audit player metadata", "audit_player_metadata.py", True),

    ("Analyse venue bowling styles", "analyse_bowling_styles_by_venue.py", True),
    ("Analyse player versus bowling styles", "analyse_player_vs_bowling_style.py", True),
    ("Validate bowling style analytics", "validate_bowling_style_outputs.py", True),

    ("Prepare pitch report template", "prepare_pitch_report_template.py", True),
    ("Validate pitch reports", "validate_pitch_reports.py", True),

    ("Build SQLite database", "build_database.py", True),
    ("Inspect SQLite database", "inspect_database.py", True)
]


if args.database_only:

    steps = [
        ("Build SQLite database", "build_database.py", True),
        ("Inspect SQLite database", "inspect_database.py", True)
    ]


def run_step(name, filename):

    script = SRC / filename

    if not script.exists():
        raise FileNotFoundError(f"Missing script: {script}")

    print("\n" + "=" * 65)
    print(name.upper())
    print("=" * 65)

    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=ROOT
    )

    if result.returncode != 0:
        raise RuntimeError(f"Failed stage: {name}")

    print("\nCompleted:", name)


def verify_validation():

    report = ROOT / "outputs" / "bowling_style_validation_report.txt"

    if not report.exists():
        raise FileNotFoundError("Bowling-style validation report missing.")

    content = report.read_text(encoding="utf-8")

    if "Overall status: PASS" not in content:
        raise RuntimeError("Bowling-style analytics validation failed.")

    print("Bowling-style validation: PASS")


def verify_pitch_reports():

    report = ROOT / "outputs" / "pitch_report_validation.txt"

    if not report.exists():
        raise FileNotFoundError("Pitch report validation report missing.")

    content = report.read_text(encoding="utf-8")

    for line in content.splitlines():

        if line.startswith("Rejected reports:"):

            rejected = int(line.split(":")[1].strip())

            if rejected > 0:
                raise RuntimeError(
                    f"{rejected} pitch reports rejected. Review the validation report."
                )

            break

    else:
        raise RuntimeError("Pitch report rejection count missing.")

    print("Pitch-report validation: PASS")


def verify_database():

    if not DATABASE.exists():
        raise FileNotFoundError("SQLite database missing.")

    connection = sqlite3.connect(DATABASE)

    try:

        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        if integrity != "ok":
            raise RuntimeError("Database integrity check failed.")

        required_tables = [
            "players",
            "matches",
            "deliveries_clean",
            "player_metadata",
            "player_batting_stats",
            "player_bowling_stats",
            "venues",
            "venue_profiles",
            "venue_bowling_style_profiles",
            "match_weather_summary",
            "player_batting_vs_bowling_style",
            "pitch_reports"
        ]

        existing = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }

        missing = set(required_tables) - existing

        if missing:
            raise RuntimeError(
                "Missing database tables: " + ", ".join(sorted(missing))
            )

        delivery_count = connection.execute(
            "SELECT COUNT(*) FROM deliveries_clean"
        ).fetchone()[0]

        pitch_count = connection.execute(
            "SELECT COUNT(*) FROM pitch_reports"
        ).fetchone()[0]

        print("\nFINAL DATABASE CHECK")
        print("====================")
        print("Integrity:", integrity)
        print("Required tables:", len(required_tables))
        print("Delivery records:", f"{delivery_count:,}")
        print("Pitch reports:", pitch_count)
        print("Database size:", round(
            DATABASE.stat().st_size / (1024 ** 3), 2
        ), "GB")

    finally:
        connection.close()


def main():

    print("\nCRICKET ANALYTICS DATA PIPELINE")
    print("================================")
    print("Project directory:", ROOT)

    completed = 0
    skipped = 0

    try:

        for name, filename, enabled in steps:

            if not enabled:
                print("\nSkipping:", name)
                skipped += 1
                continue

            run_step(name, filename)
            completed += 1

        if not args.database_only:

            verify_validation()
            verify_pitch_reports()

        verify_database()

        print("\n" + "=" * 65)
        print("PIPELINE COMPLETED SUCCESSFULLY")
        print("=" * 65)

        print("Completed stages:", completed)
        print("Skipped stages:", skipped)
        print("Database:", DATABASE)

    except Exception as error:

        print("\nPIPELINE FAILED")
        print("================")
        print("Reason:", error)
        sys.exit(1)


if __name__ == "__main__":
    main()