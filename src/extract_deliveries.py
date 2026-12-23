import json
import csv
from pathlib import Path

MATCH_DIR = Path("data/raw/all_matches")
OUTPUT_DIR = Path("data/processed")
OUTPUT_FILE = OUTPUT_DIR / "deliveries.csv"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

match_files = sorted(MATCH_DIR.glob("*.json"))

if not match_files:
    raise FileNotFoundError("No match JSON files found. Check data/raw/all_matches.")

columns = [
    "match_id",
    "date",
    "venue",
    "city",
    "match_type",
    "gender",
    "season",
    "innings_number",
    "batting_team",
    "is_super_over",
    "over_number",
    "delivery_sequence_in_over",
    "actual_delivery",
    "batter",
    "non_striker",
    "bowler",
    "batter_runs",
    "extra_runs",
    "total_runs",
    "wide_runs",
    "noball_runs",
    "bye_runs",
    "legbye_runs",
    "penalty_runs",
    "is_legal_delivery",
    "non_boundary",
    "wicket_count",
    "wicket_kinds",
    "players_out",
    "extras_json",
    "wickets_json"
]

matches_processed = 0
deliveries_processed = 0
wicket_deliveries = 0
invalid_files = []

with OUTPUT_FILE.open("w", newline="", encoding="utf-8") as output:
    writer = csv.DictWriter(output, fieldnames=columns)
    writer.writeheader()

    for match_file in match_files:

        try:
            with match_file.open("r", encoding="utf-8") as file:
                match = json.load(file)

            info = match.get("info", {}) or {}

            dates = info.get("dates", []) or []

            match_details = {
                "match_id": match_file.stem,
                "date": dates[0] if dates else "",
                "venue": info.get("venue", ""),
                "city": info.get("city", ""),
                "match_type": info.get("match_type", ""),
                "gender": info.get("gender", ""),
                "season": info.get("season", "")
            }

            innings_list = match.get("innings", []) or []

            for innings_number, innings in enumerate(innings_list, start=1):

                batting_team = innings.get("team", "")
                is_super_over = int(bool(innings.get("super_over", False)))

                for over in innings.get("overs", []) or []:

                    over_number = over.get("over", "")

                    deliveries = over.get("deliveries", []) or []

                    for sequence, delivery in enumerate(deliveries, start=1):

                        runs = delivery.get("runs", {}) or {}
                        extras = delivery.get("extras", {}) or {}
                        wickets = delivery.get("wickets", []) or []

                        batter_runs = runs.get(
                            "batter",
                            runs.get("batsman", 0)
                        )

                        wide_runs = extras.get("wides", 0)
                        noball_runs = extras.get("noballs", 0)

                        wicket_kinds = [
                            wicket.get("kind", "")
                            for wicket in wickets
                        ]

                        players_out = [
                            wicket.get("player_out", "")
                            for wicket in wickets
                        ]

                        row = {
                            **match_details,
                            "innings_number": innings_number,
                            "batting_team": batting_team,
                            "is_super_over": is_super_over,
                            "over_number": over_number,
                            "delivery_sequence_in_over": sequence,
                            "actual_delivery": delivery.get("actual_delivery", ""),
                            "batter": delivery.get("batter", ""),
                            "non_striker": delivery.get("non_striker", ""),
                            "bowler": delivery.get("bowler", ""),
                            "batter_runs": batter_runs,
                            "extra_runs": runs.get("extras", 0),
                            "total_runs": runs.get("total", 0),
                            "wide_runs": wide_runs,
                            "noball_runs": noball_runs,
                            "bye_runs": extras.get("byes", 0),
                            "legbye_runs": extras.get("legbyes", 0),
                            "penalty_runs": extras.get("penalty", 0),
                            "is_legal_delivery": int(
                                not (wide_runs or noball_runs)
                            ),
                            "non_boundary": int(
                                bool(runs.get("non_boundary", False))
                            ),
                            "wicket_count": len(wickets),
                            "wicket_kinds": "|".join(wicket_kinds),
                            "players_out": "|".join(players_out),
                            "extras_json": json.dumps(extras),
                            "wickets_json": json.dumps(wickets)
                        }

                        writer.writerow(row)

                        deliveries_processed += 1

                        if wickets:
                            wicket_deliveries += 1

            matches_processed += 1

        except (json.JSONDecodeError, OSError, TypeError, ValueError) as error:
            invalid_files.append(match_file.name)
            print("Problem reading:", match_file.name, error)

print("\nBALL-BY-BALL EXTRACTION COMPLETED")
print("--------------------------------")
print("Total match files:", len(match_files))
print("Matches processed:", matches_processed)
print("Deliveries extracted:", deliveries_processed)
print("Deliveries containing wickets:", wicket_deliveries)
print("Invalid files:", len(invalid_files))
print("Output file:", OUTPUT_FILE)