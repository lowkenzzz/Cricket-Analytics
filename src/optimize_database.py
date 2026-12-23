
import sqlite3
from pathlib import Path

DB_DIR = Path("database")
DB_FILE = DB_DIR / "cricket_analytics.db"

if not DB_FILE.exists():
    raise FileNotFoundError("Cricket database not found.")

backups = list(DB_DIR.glob("cricket_analytics_backup_*.db"))

if not backups:
    raise RuntimeError("No database backup found. Stopping safely.")

connection = sqlite3.connect(DB_FILE)

try:

    print("Checking database...")

    integrity = connection.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0]

    if integrity != "ok":
        raise RuntimeError("Existing database integrity check failed.")

    tables = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }

    if "deliveries" not in tables or "deliveries_clean" not in tables:
        raise RuntimeError("Expected delivery tables are missing.")

    # Verify both tables have identical columns
    def get_columns(table):

        return [
            row[1]
            for row in connection.execute(
                f'PRAGMA table_info("{table}")'
            )
        ]

    if get_columns("deliveries") != get_columns("deliveries_clean"):
        raise RuntimeError("Delivery table structures differ.")

    first_count = connection.execute(
        'SELECT COUNT(*) FROM "deliveries"'
    ).fetchone()[0]

    second_count = connection.execute(
        'SELECT COUNT(*) FROM "deliveries_clean"'
    ).fetchone()[0]

    if first_count != second_count:
        raise RuntimeError("Delivery record counts differ.")

    print("Checking duplicate delivery contents...")
    print("Records to compare:", first_count)

    first = connection.execute(
        'SELECT * FROM "deliveries" ORDER BY rowid'
    )

    second = connection.execute(
        'SELECT * FROM "deliveries_clean" ORDER BY rowid'
    )

    checked = 0

    while True:

        rows1 = first.fetchmany(5000)
        rows2 = second.fetchmany(5000)

        if rows1 != rows2:
            raise RuntimeError(
                "Delivery contents differ. No table was deleted."
            )

        if not rows1:
            break

        checked += len(rows1)

        if checked % 1000000 == 0:
            print("Records verified:", checked)

    print("Both delivery tables are identical.")

    # Remove only the verified duplicate
    connection.execute('DROP TABLE "deliveries"')
    connection.commit()

    print("\nDuplicate table removed.")
    print("Preparing database compaction...")

    connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    connection.execute("PRAGMA journal_mode=DELETE")

    # Reclaim unused database storage
    connection.execute("VACUUM")

    connection.execute("PRAGMA optimize")

    connection.commit()

    integrity = connection.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0]

    if integrity != "ok":
        raise RuntimeError("Final database integrity check failed.")

    remaining = connection.execute(
        "SELECT COUNT(*) FROM deliveries_clean"
    ).fetchone()[0]

    if remaining != first_count:
        raise RuntimeError("Final delivery count does not match.")

    print("\nDATABASE OPTIMISATION COMPLETED")
    print("================================")
    print("Duplicate table removed: deliveries")
    print("Preserved delivery records:", remaining)
    print("Remaining canonical table: deliveries_clean")
    print("Integrity check:", integrity)
    print("Database size:", round(DB_FILE.stat().st_size / (1024**3), 2), "GB")

finally:
    connection.close()
