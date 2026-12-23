
import sqlite3
import os

from pathlib import Path
from contextlib import closing

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware


ROOT = Path(__file__).resolve().parent.parent

DATABASE_FILE = ROOT / "database" / "cricket_analytics.db"

app = FastAPI(
    title="Cricket Analytics API",
    description=(
        "API for cricket players, matches, venues, "
        "weather and performance analytics."
    ),
    version="1.0.0"
)


# Allow local frontend applications to access this API.
# Add other frontend origins through CRICKET_CORS_ORIGINS.

allowed_origins = os.getenv(
    "CRICKET_CORS_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,"
    "http://localhost:3000,http://127.0.0.1:3000"
).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in allowed_origins],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"]
)


def get_connection():

    if not DATABASE_FILE.exists():
        raise HTTPException(
            status_code=503,
            detail="Cricket database not found."
        )

    try:

        connection = sqlite3.connect(
            str(DATABASE_FILE),
            timeout=30
        )

        connection.row_factory = sqlite3.Row

        connection.execute("PRAGMA query_only = ON")

        return connection

    except sqlite3.Error as error:

        raise HTTPException(
            status_code=503,
            detail=str(error)
        )


def check_table(connection, table):

    result = connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name = ?
        """,
        (table,)
    ).fetchone()

    if result is None:

        raise HTTPException(
            status_code=503,
            detail=f"Database table unavailable: {table}"
        )


def get_player_ids(connection, search):

    pattern = "%" + search + "%"

    rows = connection.execute(
        """
        SELECT DISTINCT p.player_id

        FROM players p

        LEFT JOIN player_metadata pm
            ON lower(p.player_id) = lower(pm.player_id)

        WHERE
            lower(p.player_name) LIKE lower(?)
            OR lower(COALESCE(pm.full_name, '')) LIKE lower(?)

        LIMIT 100
        """,
        (pattern, pattern)
    ).fetchall()

    return [
        row["player_id"]
        for row in rows
        if row["player_id"]
    ]


def get_player_filter(connection, alias, search):

    player_ids = get_player_ids(connection, search)

    if player_ids:

        placeholders = ", ".join(
            "?" for _ in player_ids
        )

        clause = (
            f"lower({alias}.player_id) IN ({placeholders})"
        )

        values = [
            player_id.lower()
            for player_id in player_ids
        ]

        return clause, values

    return (
        f"lower({alias}.player_name) LIKE lower(?)",
        ["%" + search + "%"]
    )


def search_player_table(
    connection,
    table,
    search,
    selected_columns,
    venue=None,
    match_type=None,
    bowling_type=None,
    condition_type=None,
    limit=20,
    offset=0,
    order_by="p.matches DESC"
):

    check_table(connection, table)
    check_table(connection, "player_metadata")

    player_clause, values = get_player_filter(
        connection,
        "p",
        search
    )

    conditions = [player_clause]

    if venue:

        conditions.append(
            "lower(p.venue) LIKE lower(?)"
        )

        values.append("%" + venue + "%")

    if match_type:

        conditions.append(
            "lower(p.match_type) = lower(?)"
        )

        values.append(match_type)

    if bowling_type:

        conditions.append(
            "lower(p.bowling_type) = lower(?)"
        )

        values.append(bowling_type)

    if condition_type:

        conditions.append(
            "lower(p.condition_type) = lower(?)"
        )

        values.append(condition_type)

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

        WHERE {" AND ".join(conditions)}

        ORDER BY {order_by}

        LIMIT ?
        OFFSET ?
    """

    values.extend([limit, offset])

    try:

        rows = connection.execute(
            query,
            values
        ).fetchall()

        return [dict(row) for row in rows]

    except sqlite3.Error as error:

        raise HTTPException(
            status_code=500,
            detail=f"Database query failed: {error}"
        )


@app.get("/", tags=["General"])
def home():

    return {
        "name": "Cricket Analytics API",
        "version": "1.0.0",
        "status": "running",
        "documentation": "/docs",
        "health": "/health"
    }


@app.get("/health", tags=["General"])
def health():

    with closing(get_connection()) as connection:

        tables = connection.execute(
            """
            SELECT COUNT(*)
            FROM sqlite_master
            WHERE type = 'table'
            AND name NOT LIKE 'sqlite_%'
            """
        ).fetchone()[0]

        connection.execute("SELECT 1")

        return {
            "status": "healthy",
            "database": "connected",
            "database_size_gb": round(
                DATABASE_FILE.stat().st_size / (1024 ** 3),
                2
            ),
            "database_tables": tables
        }


@app.get("/players", tags=["Players"])
def search_players(
    search: str = Query(default="", max_length=100),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0)
):

    with closing(get_connection()) as connection:

        check_table(connection, "players")
        check_table(connection, "player_metadata")

        query = """
            SELECT
                p.player_id,

                COALESCE(
                    NULLIF(pm.full_name, ''),
                    p.player_name
                ) AS player_name,

                p.player_name AS source_player_name,

                pm.country,
                pm.batting_style,
                pm.bowling_style,
                pm.bowling_type,
                pm.playing_role

            FROM players p

            LEFT JOIN player_metadata pm
                ON lower(p.player_id) = lower(pm.player_id)
        """

        values = []

        if search:

            query += """
                WHERE
                    lower(p.player_name) LIKE lower(?)
                    OR lower(COALESCE(pm.full_name, '')) LIKE lower(?)
            """

            values.extend([
                "%" + search + "%",
                "%" + search + "%"
            ])

        query += """
            ORDER BY player_name
            LIMIT ?
            OFFSET ?
        """

        values.extend([limit, offset])

        rows = connection.execute(
            query,
            values
        ).fetchall()

        return {
            "count": len(rows),
            "limit": limit,
            "offset": offset,
            "results": [dict(row) for row in rows]
        }


@app.get("/players/{player_id}", tags=["Players"])
def player_details(player_id: str):

    with closing(get_connection()) as connection:

        check_table(connection, "players")
        check_table(connection, "player_metadata")
        check_table(connection, "player_batting_stats")
        check_table(connection, "player_bowling_stats")

        player = connection.execute(
            """
            SELECT
                p.player_id,

                COALESCE(
                    NULLIF(pm.full_name, ''),
                    p.player_name
                ) AS player_name,

                p.player_name AS source_player_name,

                pm.country,
                pm.batting_style,
                pm.bowling_style,
                pm.bowling_type,
                pm.playing_role,
                pm.date_of_birth

            FROM players p

            LEFT JOIN player_metadata pm
                ON lower(p.player_id) = lower(pm.player_id)

            WHERE lower(p.player_id) = lower(?)
            """,
            (player_id,)
        ).fetchone()

        if player is None:

            raise HTTPException(
                status_code=404,
                detail="Player not found."
            )

        batting = connection.execute(
            """
            SELECT *

            FROM player_batting_stats

            WHERE lower(player_id) = lower(?)
            """,
            (player_id,)
        ).fetchall()

        bowling = connection.execute(
            """
            SELECT *

            FROM player_bowling_stats

            WHERE lower(player_id) = lower(?)
            """,
            (player_id,)
        ).fetchall()

        return {
            "player": dict(player),
            "batting_statistics": [
                dict(row) for row in batting
            ],
            "bowling_statistics": [
                dict(row) for row in bowling
            ]
        }


@app.get("/player-vs-bowling-style", tags=["Player Analytics"])
def player_vs_bowling_style(
    player: str = Query(..., min_length=1, max_length=100),
    venue: str | None = None,
    match_type: str | None = None,
    bowling_type: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0)
):

    if bowling_type and bowling_type.lower() not in {
        "pace", "spin", "mixed", "unknown"
    }:

        raise HTTPException(
            status_code=400,
            detail="Bowling type must be pace, spin, mixed or unknown."
        )

    with closing(get_connection()) as connection:

        rows = search_player_table(
            connection,
            "player_batting_vs_bowling_style",
            player,
            """
                p.venue,
                p.city,
                p.match_type,
                p.gender,
                p.innings_number,
                p.bowling_type,
                p.matches,
                p.innings_exposed_to_style,
                p.runs,
                p.balls_faced,
                p.strike_rate,
                p.bowler_credited_dismissals,
                p.runs_per_bowler_credited_dismissal,
                p.sample_size
            """,
            venue=venue,
            match_type=match_type,
            bowling_type=bowling_type,
            limit=limit,
            offset=offset,
            order_by="p.runs DESC"
        )

        return {
            "count": len(rows),
            "results": rows
        }


@app.get("/player-weather-performance", tags=["Player Analytics"])
def player_weather_performance(
    player: str = Query(..., min_length=1, max_length=100),
    match_type: str | None = None,
    condition_type: str | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0)
):

    if condition_type and condition_type.lower() not in {
        "temperature", "humidity", "precipitation", "wind"
    }:

        raise HTTPException(
            status_code=400,
            detail="Invalid condition type."
        )

    with closing(get_connection()) as connection:

        rows = search_player_table(
            connection,
            "player_batting_condition_stats",
            player,
            """
                p.match_type,
                p.gender,
                p.condition_type,
                p.condition_category,
                p.matches,
                p.innings,
                p.runs,
                p.batting_average,
                p.strike_rate,
                p.sample_size
            """,
            match_type=match_type,
            condition_type=condition_type,
            limit=limit,
            offset=offset,
            order_by="p.matches DESC, p.runs DESC"
        )

        return {
            "count": len(rows),
            "results": rows
        }


@app.get("/player-weather-bowling", tags=["Player Analytics"])
def player_weather_bowling(
    player: str = Query(..., min_length=1, max_length=100),
    match_type: str | None = None,
    condition_type: str | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0)
):

    with closing(get_connection()) as connection:

        rows = search_player_table(
            connection,
            "player_bowling_condition_stats",
            player,
            """
                p.match_type,
                p.gender,
                p.condition_type,
                p.condition_category,
                p.matches,
                p.innings,
                p.wickets,
                p.runs_conceded,
                p.bowling_average,
                p.economy_rate,
                p.bowling_strike_rate,
                p.sample_size
            """,
            match_type=match_type,
            condition_type=condition_type,
            limit=limit,
            offset=offset,
            order_by="p.matches DESC, p.wickets DESC"
        )

        return {
            "count": len(rows),
            "results": rows
        }


@app.get("/player-venue-batting", tags=["Player Analytics"])
def player_venue_batting(
    player: str = Query(..., min_length=1, max_length=100),
    venue: str | None = None,
    match_type: str | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0)
):

    with closing(get_connection()) as connection:

        rows = search_player_table(
            connection,
            "player_venue_batting_stats",
            player,
            """
                p.venue,
                p.city,
                p.match_type,
                p.matches,
                p.innings,
                p.runs,
                p.batting_average,
                p.strike_rate,
                p.highest_score,
                p.sample_size
            """,
            venue=venue,
            match_type=match_type,
            limit=limit,
            offset=offset,
            order_by="p.matches DESC, p.runs DESC"
        )

        return {
            "count": len(rows),
            "results": rows
        }


@app.get("/player-venue-bowling", tags=["Player Analytics"])
def player_venue_bowling(
    player: str = Query(..., min_length=1, max_length=100),
    venue: str | None = None,
    match_type: str | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0)
):

    with closing(get_connection()) as connection:

        rows = search_player_table(
            connection,
            "player_venue_bowling_stats",
            player,
            """
                p.venue,
                p.city,
                p.match_type,
                p.matches,
                p.innings,
                p.wickets,
                p.runs_conceded,
                p.bowling_average,
                p.economy_rate,
                p.bowling_strike_rate,
                p.sample_size
            """,
            venue=venue,
            match_type=match_type,
            limit=limit,
            offset=offset,
            order_by="p.matches DESC, p.wickets DESC"
        )

        return {
            "count": len(rows),
            "results": rows
        }


@app.get("/venues", tags=["Venues"])
def search_venues(
    search: str = Query(default="", max_length=100),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0)
):

    with closing(get_connection()) as connection:

        check_table(connection, "venues")
        check_table(connection, "venue_locations")

        query = """
            SELECT
                v.venue_id,
                v.venue_key,
                v.venue,
                v.city,
                v.match_count,
                v.innings_count,
                v.match_types,
                v.genders,
                vl.country,
                vl.latitude,
                vl.longitude,
                vl.location_precision,
                vl.location_status

            FROM venues v

            LEFT JOIN venue_locations vl
                ON lower(v.venue_key) = lower(vl.venue_key)
        """

        values = []

        if search:

            query += """
                WHERE
                    lower(v.venue) LIKE lower(?)
                    OR lower(COALESCE(v.city, '')) LIKE lower(?)
            """

            values.extend([
                "%" + search + "%",
                "%" + search + "%"
            ])

        query += """
            ORDER BY v.match_count DESC
            LIMIT ?
            OFFSET ?
        """

        values.extend([limit, offset])

        rows = connection.execute(
            query,
            values
        ).fetchall()

        return {
            "count": len(rows),
            "results": [dict(row) for row in rows]
        }


@app.get("/venue-profiles", tags=["Venues"])
def venue_profiles(
    venue: str = Query(..., min_length=1, max_length=100),
    match_type: str | None = None,
    gender: str | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0)
):

    with closing(get_connection()) as connection:

        check_table(connection, "venue_profiles")

        conditions = [
            "lower(venue) LIKE lower(?)"
        ]

        values = ["%" + venue + "%"]

        if match_type:

            conditions.append(
                "lower(match_type) = lower(?)"
            )

            values.append(match_type)

        if gender:

            conditions.append(
                "lower(gender) = lower(?)"
            )

            values.append(gender)

        query = f"""
            SELECT *

            FROM venue_profiles

            WHERE {" AND ".join(conditions)}

            ORDER BY match_count DESC

            LIMIT ?
            OFFSET ?
        """

        values.extend([limit, offset])

        rows = connection.execute(
            query,
            values
        ).fetchall()

        return {
            "count": len(rows),
            "results": [dict(row) for row in rows]
        }


@app.get("/venue-pace-spin", tags=["Venues"])
def venue_pace_spin(
    venue: str = Query(..., min_length=1, max_length=100),
    match_type: str | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0)
):

    with closing(get_connection()) as connection:

        check_table(
            connection,
            "venue_pace_spin_comparison"
        )

        conditions = [
            "lower(venue) LIKE lower(?)"
        ]

        values = ["%" + venue + "%"]

        if match_type:

            conditions.append(
                "lower(match_type) = lower(?)"
            )

            values.append(match_type)

        query = f"""
            SELECT *

            FROM venue_pace_spin_comparison

            WHERE {" AND ".join(conditions)}

            ORDER BY pace_matches + spin_matches DESC

            LIMIT ?
            OFFSET ?
        """

        values.extend([limit, offset])

        rows = connection.execute(
            query,
            values
        ).fetchall()

        return {
            "count": len(rows),
            "results": [dict(row) for row in rows]
        }


@app.get("/matches/{match_id}/weather", tags=["Weather"])
def match_weather(match_id: str):

    with closing(get_connection()) as connection:

        check_table(connection, "match_weather_summary")

        row = connection.execute(
            """
            SELECT *
            FROM match_weather_summary
            WHERE match_id = ?
            """,
            (match_id,)
        ).fetchone()

        if row is None:

            raise HTTPException(
                status_code=404,
                detail="Weather information not found for this match."
            )

        return dict(row)


@app.get("/matches/{match_id}/pitch-report", tags=["Pitch Reports"])
def match_pitch_report(match_id: str):

    with closing(get_connection()) as connection:

        check_table(connection, "pitch_reports")

        rows = connection.execute(
            """
            SELECT *
            FROM pitch_reports
            WHERE match_id = ?
            """,
            (match_id,)
        ).fetchall()

        return {
            "match_id": match_id,
            "status": "available" if rows else "no_report_available",
            "count": len(rows),
            "results": [dict(row) for row in rows]
        }

