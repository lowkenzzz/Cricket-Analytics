import sqlite3
from pathlib import Path

DATABASE_FILE = Path("database/cricket_analytics.db")

if not DATABASE_FILE.exists():
    raise FileNotFoundError("Database has not been created.")

connection = sqlite3.connect(DATABASE_FILE)

try:

    print("\nCRICKET DATABASE VERIFICATION")
    print("=============================")

    integrity = connection.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0]

    print("Integrity check:", integrity)

    tables = connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        ORDER BY name
        """
    ).fetchall()

    print("\nTOTAL TABLES:", len(tables))

    print("\nTABLE RECORD COUNTS:")

    for (table,) in tables:

        count = connection.execute(
            f'SELECT COUNT(*) FROM "{table}"'
        ).fetchone()[0]

        print(f"{table}: {count:,}")

    print("\nSAMPLE PLAYER DATA:")

    if any(row[0] == "players" for row in tables):

        results = connection.execute(
            """
            SELECT player_name, player_id
            FROM players
            LIMIT 5
            """
        ).fetchall()

        for row in results:
            print(row)

    print("\nSAMPLE PLAYER PERFORMANCE:")

    if any(
        row[0] == "player_batting_vs_bowling_style"
        for row in tables
    ):

        results = connection.execute(
            """
            SELECT
                player_name,
                venue,
                bowling_type,
                matches,
                runs,
                strike_rate
            FROM player_batting_vs_bowling_style
            ORDER BY runs DESC
            LIMIT 5
            """
        ).fetchall()

        for row in results:
            print(row)

finally:

    connection.close()