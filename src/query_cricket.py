
import sqlite3
from pathlib import Path

DATABASE_FILE = Path("database/cricket_analytics.db")


def table_exists(connection, table):

    result = connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name = ?
        """,
        (table,)
    ).fetchone()

    return result is not None


def show_results(rows):

    if not rows:
        print("\nNo matching records found.")
        return

    columns = rows[0].keys()

    widths = {}

    for column in columns:

        values = [
            str(row[column]) if row[column] is not None else "N/A"
            for row in rows
        ]

        widths[column] = min(
            max(len(column), max(len(value) for value in values)),
            28
        )

    print()

    print(" | ".join(
        column[:28].ljust(widths[column])
        for column in columns
    ))

    print("-+-".join(
        "-" * widths[column]
        for column in columns
    ))

    for row in rows:

        print(" | ".join(
            str(row[column] if row[column] is not None else "N/A")[:28].ljust(widths[column])
            for column in columns
        ))

    print("\nRecords found:", len(rows))


def search_player_query(
    connection,
    table,
    player,
    selected_columns,
    extra_query="",
    extra_values=None
):

    required_tables = [table, "player_metadata"]

    for name in required_tables:

        if not table_exists(connection, name):
            print("Required database table missing:", name)
            print("Rebuild the database using build_database.py.")
            return

    query = f"""
        SELECT
            COALESCE(
                NULLIF(pm.full_name, ''),
                p.player_name
            ) AS player_name,
            p.player_name AS source_player_name,
            {selected_columns}
        FROM "{table}" p
        LEFT JOIN player_metadata pm
            ON lower(p.player_id) = lower(pm.player_id)
        WHERE (
            lower(p.player_name) LIKE lower(?)
            OR lower(COALESCE(pm.full_name, '')) LIKE lower(?)
        )
    """

    values = [
        "%" + player + "%",
        "%" + player + "%"
    ]

    if extra_query:
        query += extra_query
        values.extend(extra_values or [])

    query += " LIMIT 50"

    rows = connection.execute(
        query,
        values
    ).fetchall()

    show_results(rows)


def main():

    if not DATABASE_FILE.exists():

        print("Database not found.")
        print("Run: python src/build_database.py")
        return

    connection = sqlite3.connect(DATABASE_FILE)

    connection.row_factory = sqlite3.Row

    try:

        print("\nCRICKET ANALYTICS DATABASE")
        print("==========================")

        while True:

            print("\n1. Search player vs bowling style")
            print("2. Search player weather performance")
            print("3. Search venue profiles")
            print("4. Search pace vs spin venue profiles")
            print("5. Search player batting statistics")
            print("6. Exit")

            choice = input("\nEnter your choice: ").strip()

            # OPTION 1: Player vs bowling style
            if choice == "1":

                player = input(
                    "Enter player name: "
                ).strip()

                if not player:
                    print("Player name cannot be empty.")
                    continue

                venue = input(
                    "Enter venue (press Enter for all): "
                ).strip()

                extra_query = ""

                extra_values = []

                if venue:

                    extra_query = """
                        AND lower(p.venue) LIKE lower(?)
                    """

                    extra_values.append("%" + venue + "%")

                extra_query += """
                    ORDER BY p.runs DESC
                """

                search_player_query(
                    connection,
                    "player_batting_vs_bowling_style",
                    player,
                    """
                        p.venue,
                        p.city,
                        p.match_type,
                        p.bowling_type,
                        p.matches,
                        p.runs,
                        p.balls_faced,
                        p.strike_rate,
                        p.bowler_credited_dismissals
                    """,
                    extra_query,
                    extra_values
                )

            # OPTION 2: Player weather performance
            elif choice == "2":

                player = input(
                    "Enter player name: "
                ).strip()

                if not player:
                    print("Player name cannot be empty.")
                    continue

                search_player_query(
                    connection,
                    "player_batting_condition_stats",
                    player,
                    """
                        p.match_type,
                        p.gender,
                        p.condition_type,
                        p.condition_category,
                        p.matches,
                        p.runs,
                        p.batting_average,
                        p.strike_rate
                    """,
                    """
                        ORDER BY
                            p.condition_type,
                            p.matches DESC
                    """
                )

            # OPTION 3: Venue profiles
            elif choice == "3":

                if not table_exists(connection, "venue_profiles"):
                    print("Venue profile table not found.")
                    continue

                venue = input(
                    "Enter venue (press Enter for all): "
                ).strip()

                query = """
                    SELECT
                        venue,
                        city,
                        match_type,
                        gender,
                        innings_number,
                        match_count,
                        innings_count,
                        average_score,
                        median_score,
                        average_wickets_lost,
                        average_run_rate
                    FROM venue_profiles
                    WHERE lower(venue) LIKE lower(?)
                    ORDER BY match_count DESC
                    LIMIT 50
                """

                rows = connection.execute(
                    query,
                    ("%" + venue + "%",)
                ).fetchall()

                show_results(rows)

            # OPTION 4: Pace vs spin comparisons
            elif choice == "4":

                if not table_exists(
                    connection,
                    "venue_pace_spin_comparison"
                ):
                    print("Pace-spin comparison table not found.")
                    continue

                venue = input(
                    "Enter venue (press Enter for all): "
                ).strip()

                query = """
                    SELECT
                        venue,
                        city,
                        match_type,
                        gender,
                        balls_per_over,
                        pace_matches,
                        spin_matches,
                        pace_wickets,
                        spin_wickets,
                        pace_economy,
                        spin_economy,
                        pace_wickets_per_100_balls,
                        spin_wickets_per_100_balls,
                        higher_observed_wicket_rate,
                        sample_status
                    FROM venue_pace_spin_comparison
                    WHERE lower(venue) LIKE lower(?)
                    ORDER BY pace_matches + spin_matches DESC
                    LIMIT 50
                """

                rows = connection.execute(
                    query,
                    ("%" + venue + "%",)
                ).fetchall()

                show_results(rows)

            # OPTION 5: Player batting statistics
            elif choice == "5":

                player = input(
                    "Enter player name: "
                ).strip()

                if not player:
                    print("Player name cannot be empty.")
                    continue

                search_player_query(
                    connection,
                    "player_batting_stats",
                    player,
                    """
                        p.match_type,
                        p.gender,
                        p.matches,
                        p.innings,
                        p.runs,
                        p.batting_average,
                        p.strike_rate,
                        p.highest_score,
                        p.fours,
                        p.sixes
                    """,
                    """
                        ORDER BY p.runs DESC
                    """
                )

            # OPTION 6: Exit
            elif choice == "6":

                print("\nClosing database connection.")
                break

            else:

                print("Invalid choice. Enter a number from 1 to 6.")

    except sqlite3.Error as error:

        print("\nDatabase error:", error)

    finally:

        connection.close()


if __name__ == "__main__":
    main()
