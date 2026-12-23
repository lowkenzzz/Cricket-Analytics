
import csv
import json
from pathlib import Path

DATA_DIR = Path("data/processed")
OUTPUT_DIR = Path("outputs")

DELIVERIES_FILE = DATA_DIR / "deliveries_clean.csv"
APPEARANCES_FILE = DATA_DIR / "match_players.csv"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

if not DELIVERIES_FILE.exists():
    raise FileNotFoundError("Run data validation first.")

if not APPEARANCES_FILE.exists():
    raise FileNotFoundError("match_players.csv not found.")

# Dismissals that are not counted as a batter being out
NOT_OUT_KINDS = {"retired hurt", "retired not out"}

# Dismissals credited to the bowler
BOWLER_WICKETS = {
    "bowled",
    "caught",
    "caught and bowled",
    "lbw",
    "stumped",
    "hit wicket"
}

# Map each player's name in a match to their player ID
appearances = {}

with APPEARANCES_FILE.open("r", newline="", encoding="utf-8") as file:
    reader = csv.DictReader(file)

    for row in reader:
        match_id = row["match_id"].strip()
        name = " ".join(row["player_name"].split())

        appearances[(match_id, name.casefold())] = {
            "player_id": row.get("player_id", "").strip(),
            "team": row.get("team", "").strip()
        }


def get_player(match_id, name):

    name = " ".join((name or "").split())

    if not name:
        return None

    reference = appearances.get((match_id, name.casefold()), {})

    player_id = reference.get("player_id", "")

    if player_id:
        player_key = "id:" + player_id
    else:
        player_key = "name:" + name.casefold()

    return {
        "player_id": player_id,
        "player_key": player_key,
        "player_name": name,
        "team": reference.get("team", "")
    }


batting_innings = {}
bowling_innings = {}


def get_batting_record(player, match_id, innings_number, metadata, team):

    key = (match_id, innings_number, player["player_key"])

    if key not in batting_innings:
        batting_innings[key] = {
            **metadata,
            "innings_number": innings_number,
            "player_id": player["player_id"],
            "player_key": player["player_key"],
            "player_name": player["player_name"],
            "team": team,
            "runs": 0,
            "balls_faced": 0,
            "fours": 0,
            "sixes": 0,
            "dismissed": False,
            "dismissal_kinds": set()
        }

    return batting_innings[key]


def get_bowling_record(player, match_id, innings_number, metadata):

    key = (match_id, innings_number, player["player_key"])

    if key not in bowling_innings:
        bowling_innings[key] = {
            **metadata,
            "innings_number": innings_number,
            "player_id": player["player_id"],
            "player_key": player["player_key"],
            "player_name": player["player_name"],
            "team": player["team"],
            "runs_conceded": 0,
            "legal_balls": 0,
            "wickets": 0,
            "wide_runs": 0,
            "noball_runs": 0,
            "wide_deliveries": 0,
            "no_ball_deliveries": 0,
            "dot_balls": 0
        }

    return bowling_innings[key]


# Read and process every cleaned delivery
with DELIVERIES_FILE.open("r", newline="", encoding="utf-8") as file:

    reader = csv.DictReader(file)

    for row in reader:

        match_id = row["match_id"]
        innings_number = int(row["innings_number"])

        # Exclude Super Overs from standard player statistics
        if int(row.get("is_super_over") or 0) == 1:
            continue

        metadata = {
            "match_id": match_id,
            "date": row.get("date", ""),
            "venue": row.get("venue", ""),
            "city": row.get("city", ""),
            "match_type": row.get("match_type", "") or "Unknown",
            "gender": row.get("gender", "") or "Unknown",
            "season": row.get("season", "")
        }

        batting_team = row.get("batting_team", "")

        batter = get_player(match_id, row["batter"])
        non_striker = get_player(match_id, row["non_striker"])
        bowler = get_player(match_id, row["bowler"])

        # Create batting records for both batters at the crease
        if batter:
            batter_record = get_batting_record(
                batter, match_id, innings_number, metadata, batting_team
            )
        else:
            batter_record = None

        if non_striker:
            get_batting_record(
                non_striker, match_id, innings_number, metadata, batting_team
            )

        # Calculate batting performance
        if batter_record:

            batter_runs = int(row["batter_runs"])
            wide_runs = int(row["wide_runs"])
            non_boundary = int(row["non_boundary"])

            batter_record["runs"] += batter_runs

            # No-balls count as balls faced, wides do not
            if wide_runs == 0:
                batter_record["balls_faced"] += 1

            if batter_runs == 4 and non_boundary == 0:
                batter_record["fours"] += 1

            if batter_runs == 6 and non_boundary == 0:
                batter_record["sixes"] += 1

        # Create bowling record
        bowler_record = None

        if bowler:
            bowler_record = get_bowling_record(
                bowler, match_id, innings_number, metadata
            )

        # Calculate bowling performance
        if bowler_record:

            total_runs = int(row["total_runs"])
            byes = int(row["bye_runs"])
            legbyes = int(row["legbye_runs"])
            penalty = int(row["penalty_runs"])
            wide_runs = int(row["wide_runs"])
            noball_runs = int(row["noball_runs"])

            runs_conceded = total_runs - byes - legbyes - penalty

            if runs_conceded < 0:
                raise ValueError(
                    f"Negative bowling runs found in match {match_id}"
                )

            bowler_record["runs_conceded"] += runs_conceded
            bowler_record["wide_runs"] += wide_runs
            bowler_record["noball_runs"] += noball_runs

            if wide_runs > 0:
                bowler_record["wide_deliveries"] += 1

            if noball_runs > 0:
                bowler_record["no_ball_deliveries"] += 1

            legal_delivery = int(row["is_legal_delivery"])

            bowler_record["legal_balls"] += legal_delivery

            if legal_delivery == 1 and total_runs == 0:
                bowler_record["dot_balls"] += 1

        # Process wickets and dismissal types
        wickets = json.loads(row.get("wickets_json") or "[]")

        for wicket in wickets:

            player_out = get_player(
                match_id,
                wicket.get("player_out", "")
            )

            wicket_kind = wicket.get("kind", "").strip().lower()

            if player_out:

                dismissed_record = get_batting_record(
                    player_out,
                    match_id,
                    innings_number,
                    metadata,
                    batting_team
                )

                dismissed_record["dismissal_kinds"].add(wicket_kind)

                if wicket_kind not in NOT_OUT_KINDS:
                    dismissed_record["dismissed"] = True

            # Only count wickets credited to the bowler
            if bowler_record and wicket_kind in BOWLER_WICKETS:
                bowler_record["wickets"] += 1


# Aggregate batting innings into player statistics
batting_totals = {}

for record in batting_innings.values():

    key = (
        record["player_key"],
        record["match_type"],
        record["gender"]
    )

    if key not in batting_totals:
        batting_totals[key] = {
            "player_id": record["player_id"],
            "player_name": record["player_name"],
            "match_type": record["match_type"],
            "gender": record["gender"],
            "matches": set(),
            "innings": 0,
            "runs": 0,
            "balls_faced": 0,
            "fours": 0,
            "sixes": 0,
            "dismissals": 0,
            "not_outs": 0,
            "highest_score": 0,
            "highest_score_not_out": 0
        }

    stats = batting_totals[key]

    stats["matches"].add(record["match_id"])
    stats["innings"] += 1
    stats["runs"] += record["runs"]
    stats["balls_faced"] += record["balls_faced"]
    stats["fours"] += record["fours"]
    stats["sixes"] += record["sixes"]

    if record["dismissed"]:
        stats["dismissals"] += 1
    else:
        stats["not_outs"] += 1

    if record["runs"] > stats["highest_score"]:
        stats["highest_score"] = record["runs"]
        stats["highest_score_not_out"] = int(not record["dismissed"])

    elif record["runs"] == stats["highest_score"]:
        if not record["dismissed"]:
            stats["highest_score_not_out"] = 1


batting_stats_rows = []

for stats in batting_totals.values():

    runs = stats["runs"]
    balls = stats["balls_faced"]
    dismissals = stats["dismissals"]

    batting_stats_rows.append({
        "player_id": stats["player_id"],
        "player_name": stats["player_name"],
        "match_type": stats["match_type"],
        "gender": stats["gender"],
        "matches": len(stats["matches"]),
        "innings": stats["innings"],
        "runs": runs,
        "balls_faced": balls,
        "fours": stats["fours"],
        "sixes": stats["sixes"],
        "dismissals": dismissals,
        "not_outs": stats["not_outs"],
        "batting_average": round(runs / dismissals, 2) if dismissals else "",
        "strike_rate": round(runs * 100 / balls, 2) if balls else "",
        "highest_score": stats["highest_score"],
        "highest_score_not_out": stats["highest_score_not_out"]
    })


# Aggregate bowling innings into player statistics
bowling_totals = {}

for record in bowling_innings.values():

    key = (
        record["player_key"],
        record["match_type"],
        record["gender"]
    )

    if key not in bowling_totals:
        bowling_totals[key] = {
            "player_id": record["player_id"],
            "player_name": record["player_name"],
            "match_type": record["match_type"],
            "gender": record["gender"],
            "matches": set(),
            "innings": 0,
            "runs_conceded": 0,
            "legal_balls": 0,
            "wickets": 0,
            "wide_runs": 0,
            "noball_runs": 0,
            "dot_balls": 0
        }

    stats = bowling_totals[key]

    stats["matches"].add(record["match_id"])
    stats["innings"] += 1
    stats["runs_conceded"] += record["runs_conceded"]
    stats["legal_balls"] += record["legal_balls"]
    stats["wickets"] += record["wickets"]
    stats["wide_runs"] += record["wide_runs"]
    stats["noball_runs"] += record["noball_runs"]
    stats["dot_balls"] += record["dot_balls"]


bowling_stats_rows = []

for stats in bowling_totals.values():

    runs = stats["runs_conceded"]
    balls = stats["legal_balls"]
    wickets = stats["wickets"]

    overs = f"{balls // 6}.{balls % 6}"

    bowling_stats_rows.append({
        "player_id": stats["player_id"],
        "player_name": stats["player_name"],
        "match_type": stats["match_type"],
        "gender": stats["gender"],
        "matches": len(stats["matches"]),
        "innings": stats["innings"],
        "legal_balls": balls,
        "overs": overs,
        "runs_conceded": runs,
        "wickets": wickets,
        "bowling_average": round(runs / wickets, 2) if wickets else "",
        "economy_rate": round(runs * 6 / balls, 2) if balls else "",
        "bowling_strike_rate": round(balls / wickets, 2) if wickets else "",
        "wide_runs": stats["wide_runs"],
        "noball_runs": stats["noball_runs"],
        "dot_balls": stats["dot_balls"]
    })


# Prepare individual innings records
batting_innings_rows = []

for record in batting_innings.values():

    batting_innings_rows.append({
        "match_id": record["match_id"],
        "date": record["date"],
        "venue": record["venue"],
        "city": record["city"],
        "match_type": record["match_type"],
        "gender": record["gender"],
        "season": record["season"],
        "innings_number": record["innings_number"],
        "player_id": record["player_id"],
        "player_name": record["player_name"],
        "team": record["team"],
        "runs": record["runs"],
        "balls_faced": record["balls_faced"],
        "fours": record["fours"],
        "sixes": record["sixes"],
        "dismissed": int(record["dismissed"]),
        "not_out": int(not record["dismissed"]),
        "dismissal_kinds": "|".join(sorted(record["dismissal_kinds"]))
    })


bowling_innings_rows = []

for record in bowling_innings.values():

    balls = record["legal_balls"]

    bowling_innings_rows.append({
        "match_id": record["match_id"],
        "date": record["date"],
        "venue": record["venue"],
        "city": record["city"],
        "match_type": record["match_type"],
        "gender": record["gender"],
        "season": record["season"],
        "innings_number": record["innings_number"],
        "player_id": record["player_id"],
        "player_name": record["player_name"],
        "team": record["team"],
        "legal_balls": balls,
        "overs": f"{balls // 6}.{balls % 6}",
        "runs_conceded": record["runs_conceded"],
        "wickets": record["wickets"],
        "wide_runs": record["wide_runs"],
        "noball_runs": record["noball_runs"],
        "wide_deliveries": record["wide_deliveries"],
        "no_ball_deliveries": record["no_ball_deliveries"],
        "dot_balls": record["dot_balls"]
    })


def save_csv(filename, rows, columns):

    path = DATA_DIR / filename

    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    print("Created:", path)


save_csv(
    "player_batting_innings.csv",
    batting_innings_rows,
    [
        "match_id", "date", "venue", "city", "match_type",
        "gender", "season", "innings_number", "player_id",
        "player_name", "team", "runs", "balls_faced", "fours",
        "sixes", "dismissed", "not_out", "dismissal_kinds"
    ]
)

save_csv(
    "player_bowling_innings.csv",
    bowling_innings_rows,
    [
        "match_id", "date", "venue", "city", "match_type",
        "gender", "season", "innings_number", "player_id",
        "player_name", "team", "legal_balls", "overs",
        "runs_conceded", "wickets", "wide_runs", "noball_runs",
        "wide_deliveries", "no_ball_deliveries", "dot_balls"
    ]
)

save_csv(
    "player_batting_stats.csv",
    batting_stats_rows,
    [
        "player_id", "player_name", "match_type", "gender",
        "matches", "innings", "runs", "balls_faced", "fours",
        "sixes", "dismissals", "not_outs", "batting_average",
        "strike_rate", "highest_score", "highest_score_not_out"
    ]
)

save_csv(
    "player_bowling_stats.csv",
    bowling_stats_rows,
    [
        "player_id", "player_name", "match_type", "gender",
        "matches", "innings", "legal_balls", "overs",
        "runs_conceded", "wickets", "bowling_average",
        "economy_rate", "bowling_strike_rate", "wide_runs",
        "noball_runs", "dot_balls"
    ]
)

print("\nPLAYER STATISTICS COMPLETED")
print("===========================")
print("Batting innings:", len(batting_innings_rows))
print("Bowling innings:", len(bowling_innings_rows))
print("Batting player-format records:", len(batting_stats_rows))
print("Bowling player-format records:", len(bowling_stats_rows))
print("Super Overs excluded from standard statistics.")
