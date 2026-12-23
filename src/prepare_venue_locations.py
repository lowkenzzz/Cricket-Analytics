
import csv
import json
import re
import time
import requests
import unicodedata
from pathlib import Path

DATA_DIR = Path("data/processed")

VENUE_FILE = DATA_DIR / "venues.csv"
OUTPUT_FILE = DATA_DIR / "venue_locations.csv"
REVIEW_FILE = DATA_DIR / "venue_locations_review.csv"

API_URL = "https://geocoding-api.open-meteo.com/v1/search"


def normalize(value):

    value = unicodedata.normalize(
        "NFKD", value
    ).encode("ascii", "ignore").decode("utf-8")

    return re.sub(r"[^a-z0-9]", "", value.casefold())


def read_existing_locations():

    existing = {}

    if OUTPUT_FILE.exists():

        with OUTPUT_FILE.open(
            "r", newline="", encoding="utf-8"
        ) as file:

            for row in csv.DictReader(file):
                existing[row["venue_key"]] = row

    return existing


def save_csv(path, columns, rows):

    with path.open(
        "w", newline="", encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file, fieldnames=columns
        )

        writer.writeheader()
        writer.writerows(rows)


if not VENUE_FILE.exists():
    raise FileNotFoundError("venues.csv not found. Run venue analysis first.")

with VENUE_FILE.open(
    "r", newline="", encoding="utf-8"
) as file:

    venues = list(csv.DictReader(file))


existing = read_existing_locations()
city_cache = {}

columns = [
    "venue_key",
    "venue_id",
    "venue",
    "city",
    "country",
    "admin1",
    "latitude",
    "longitude",
    "timezone",
    "location_precision",
    "location_status",
    "lookup_query",
    "candidates_json"
]

location_rows = []

print("Identifying cricket venue locations...\n")

for index, venue in enumerate(venues, start=1):

    key = venue["venue_key"]
    city = venue.get("city", "").strip()
    venue_name = venue.get("venue", "").strip()

    previous = existing.get(key, {})

    # Preserve previously entered coordinates
    if previous.get("latitude") and previous.get("longitude"):

        location_rows.append({
            **{
                column: previous.get(column, "")
                for column in columns
            },
            "venue": venue_name,
            "city": city
        })

        continue

    query = city or venue_name

    result_row = {
        "venue_key": key,
        "venue_id": venue.get("venue_id", ""),
        "venue": venue_name,
        "city": city,
        "country": "",
        "admin1": "",
        "latitude": "",
        "longitude": "",
        "timezone": "",
        "location_precision": "",
        "location_status": "not_found",
        "lookup_query": query,
        "candidates_json": "[]"
    }

    if not query:
        result_row["location_status"] = "missing_city"
        location_rows.append(result_row)
        continue

    try:

        if query not in city_cache:

            response = requests.get(
                API_URL,
                params={
                    "name": query,
                    "count": 10,
                    "language": "en",
                    "format": "json"
                },
                timeout=30
            )

            response.raise_for_status()

            city_cache[query] = response.json().get(
                "results", []
            )

            time.sleep(0.25)

        results = city_cache[query]

        candidates = []

        for item in results:

            candidates.append({
                "name": item.get("name", ""),
                "country": item.get("country", ""),
                "admin1": item.get("admin1", ""),
                "latitude": item.get("latitude", ""),
                "longitude": item.get("longitude", ""),
                "timezone": item.get("timezone", "")
            })

        result_row["candidates_json"] = json.dumps(
            candidates, ensure_ascii=False
        )

        exact_matches = [
            item for item in candidates
            if normalize(item["name"]) == normalize(query)
        ]

        if len(exact_matches) == 1:

            selected = exact_matches[0]

            result_row.update({
                "country": selected["country"],
                "admin1": selected["admin1"],
                "latitude": selected["latitude"],
                "longitude": selected["longitude"],
                "timezone": selected["timezone"],
                "location_precision": "city_center_proxy",
                "location_status": "city_match"
            })

        elif len(exact_matches) > 1:

            result_row["location_status"] = "ambiguous_city"

        else:

            result_row["location_status"] = "needs_manual_review"

    except requests.RequestException as error:

        result_row["location_status"] = "geocoding_error"

        print("Geocoding error:", query, error)

    location_rows.append(result_row)

    if index % 25 == 0:
        print("Processed venues:", index)


save_csv(OUTPUT_FILE, columns, location_rows)

unresolved_rows = [
    row for row in location_rows
    if not row["latitude"] or not row["longitude"]
]

save_csv(REVIEW_FILE, columns, unresolved_rows)

resolved_count = len(location_rows) - len(unresolved_rows)

print("\nLOCATION IDENTIFICATION COMPLETED")
print("==================================")
print("Total venues:", len(location_rows))
print("Locations identified:", resolved_count)
print("Locations needing review:", len(unresolved_rows))
print("Location file:", OUTPUT_FILE)
print("Review file:", REVIEW_FILE)
