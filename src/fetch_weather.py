
import csv
import json
import time
import hashlib
import requests
from pathlib import Path
from collections import defaultdict
from datetime import datetime

RAW_DIR = Path("data/raw/all_matches")
DATA_DIR = Path("data/processed")

LOCATION_FILE = DATA_DIR / "venue_locations.csv"

CACHE_DIR = Path("data/raw/weather_cache")

VENUE_WEATHER_FILE = DATA_DIR / "weather_by_venue_date.csv"
MATCH_WEATHER_FILE = DATA_DIR / "match_weather_daily.csv"

API_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"

# NASA POWER daily meteorological parameters
PARAMETERS = [
    "T2M",
    "T2M_MAX",
    "T2M_MIN",
    "RH2M",
    "PRECTOTCORR",
    "WS10M",
    "WD10M"
]

# Used if the wind direction parameter is unavailable
CORE_PARAMETERS = [
    "T2M",
    "T2M_MAX",
    "T2M_MIN",
    "RH2M",
    "PRECTOTCORR",
    "WS10M"
]

PARAMETER_COLUMNS = {
    "T2M": "temperature_mean_c",
    "T2M_MAX": "temperature_max_c",
    "T2M_MIN": "temperature_min_c",
    "RH2M": "relative_humidity_percent",
    "PRECTOTCORR": "precipitation_mm_day",
    "WS10M": "wind_speed_10m_m_s",
    "WD10M": "wind_direction_10m_deg"
}

OUTPUT_COLUMNS = [
    "venue_key",
    "venue_id",
    "venue",
    "city",
    "country",
    "match_date",
    "latitude",
    "longitude",
    "location_precision",
    "temperature_mean_c",
    "temperature_max_c",
    "temperature_min_c",
    "relative_humidity_percent",
    "precipitation_mm_day",
    "wind_speed_10m_m_s",
    "wind_direction_10m_deg",
    "weather_status",
    "weather_source",
    "weather_time_standard",
    "spatial_resolution_note"
]

RAW_DIR.mkdir(parents=True, exist_ok=True)
CACHE_DIR.mkdir(parents=True, exist_ok=True)

if not RAW_DIR.exists() or not LOCATION_FILE.exists():
    raise FileNotFoundError("Raw matches or venue locations are missing.")


def get_venue_key(venue_id, venue_name):

    if venue_id:
        return "id:" + venue_id

    return "name:" + " ".join(
        (venue_name or "").casefold().split()
    )


def clean_value(value):

    if value is None:
        return ""

    try:
        value = float(value)

        if value <= -900:
            return ""

        return value

    except (ValueError, TypeError):
        return ""


def save_csv(path, columns, rows):

    with path.open(
        "w", newline="", encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file, fieldnames=columns
        )

        writer.writeheader()
        writer.writerows(rows)


# Load geographical coordinates
location_map = {}

with LOCATION_FILE.open(
    "r", newline="", encoding="utf-8"
) as file:

    for row in csv.DictReader(file):

        location_map[row["venue_key"]] = row


# Read all match dates from original JSON files
venue_dates = defaultdict(set)
venue_details = {}
match_date_rows = []

invalid_matches = 0

print("Reading match dates and venues...")

for match_file in RAW_DIR.glob("*.json"):

    try:

        with match_file.open("r", encoding="utf-8") as file:
            match = json.load(file)

        info = match.get("info", {}) or {}

        venue_name = info.get("venue", "") or ""
        city = info.get("city", "") or ""

        registry = info.get("registry", {}) or {}
        venue_registry = registry.get("venues", {}) or {}

        venue_id = venue_registry.get(venue_name, "")

        venue_key = get_venue_key(
            venue_id, venue_name
        )

        dates = info.get("dates", []) or []

        venue_details[venue_key] = {
            "venue_id": venue_id,
            "venue": venue_name,
            "city": city
        }

        for match_date in dates:

            datetime.strptime(match_date, "%Y-%m-%d")

            venue_dates[venue_key].add(match_date)

            match_date_rows.append({
                "match_id": match_file.stem,
                "match_date": match_date,
                "venue_key": venue_key,
                "venue_id": venue_id,
                "venue": venue_name,
                "city": city
            })

    except (json.JSONDecodeError, OSError, ValueError, TypeError):
        invalid_matches += 1

print("Matches with readable dates:", len(match_date_rows))
print("Invalid match files:", invalid_matches)
print("Unique venues:", len(venue_dates))


# Group venues sharing exactly the same coordinates
location_groups = {}

missing_locations = 0

for venue_key, dates in venue_dates.items():

    location = location_map.get(venue_key, {})

    try:

        latitude = float(location["latitude"])
        longitude = float(location["longitude"])

        if not (-90 <= latitude <= 90):
            raise ValueError("Invalid latitude")

        if not (-180 <= longitude <= 180):
            raise ValueError("Invalid longitude")

    except (ValueError, TypeError, KeyError):

        missing_locations += 1
        continue

    coordinate_key = (
        round(latitude, 5),
        round(longitude, 5)
    )

    if coordinate_key not in location_groups:

        location_groups[coordinate_key] = {
            "latitude": latitude,
            "longitude": longitude,
            "venues": set(),
            "dates": set()
        }

    location_groups[coordinate_key]["venues"].add(venue_key)

    location_groups[coordinate_key]["dates"].update(dates)


print("Unique weather locations:", len(location_groups))
print("Venues without coordinates:", missing_locations)


def fetch_nasa_weather(latitude, longitude, start_date, end_date, parameters):

    params = {
        "parameters": ",".join(parameters),
        "community": "AG",
        "longitude": longitude,
        "latitude": latitude,
        "start": start_date.replace("-", ""),
        "end": end_date.replace("-", ""),
        "time-standard": "LST",
        "format": "JSON"
    }

    for attempt in range(3):

        try:

            response = requests.get(
                API_URL,
                params=params,
                timeout=120
            )

            if response.status_code == 429 or response.status_code >= 500:

                if attempt < 2:
                    time.sleep(2 ** (attempt + 1))
                    continue

            response.raise_for_status()

            result = response.json()

            parameter_data = (
                result.get("properties", {})
                .get("parameter", {})
            )

            if not parameter_data:
                raise ValueError("Weather response has no parameter data.")

            return parameter_data

        except requests.RequestException:

            if attempt == 2:
                raise

            time.sleep(2 ** (attempt + 1))


def get_cache_path(latitude, longitude):

    value = f"{latitude},{longitude}"

    key = hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()[:16]

    return CACHE_DIR / f"nasa_weather_{key}.json"


# Download or reuse weather data
weather_by_coordinate = {}
api_errors = 0
cache_hits = 0

print("\nFetching historical weather...\n")

for index, (coordinate, group) in enumerate(
    location_groups.items(), start=1
):

    latitude = group["latitude"]
    longitude = group["longitude"]

    required_dates = sorted(group["dates"])

    start_date = min(required_dates)
    end_date = max(required_dates)

    cache_path = get_cache_path(latitude, longitude)

    weather_data = {}

    # Check whether existing cache covers all required dates
    if cache_path.exists():

        try:

            cache = json.loads(
                cache_path.read_text(encoding="utf-8")
            )

            weather_data = cache.get("weather", {})

            if not all(
                date in weather_data
                for date in required_dates
            ):
                weather_data = {}

            else:
                cache_hits += 1

        except (json.JSONDecodeError, OSError):
            weather_data = {}

    # Download weather if cache is incomplete
    if not weather_data:

        try:

            try:

                parameter_data = fetch_nasa_weather(
                    latitude,
                    longitude,
                    start_date,
                    end_date,
                    PARAMETERS
                )

            except (requests.RequestException, ValueError):

                print("Retrying with core weather parameters...")

                parameter_data = fetch_nasa_weather(
                    latitude,
                    longitude,
                    start_date,
                    end_date,
                    CORE_PARAMETERS
                )

            for date in required_dates:

                date_key = date.replace("-", "")

                values = {}

                for parameter, column in PARAMETER_COLUMNS.items():

                    parameter_dates = parameter_data.get(
                        parameter, {}
                    )

                    values[column] = clean_value(
                        parameter_dates.get(date_key)
                    )

                has_values = any(
                    value != ""
                    for value in values.values()
                )

                values["weather_status"] = (
                    "ok" if has_values else "missing_weather_values"
                )

                weather_data[date] = values

            cache = {
                "latitude": latitude,
                "longitude": longitude,
                "weather": weather_data
            }

            cache_path.write_text(
                json.dumps(cache),
                encoding="utf-8"
            )

            time.sleep(0.5)

        except (
            requests.RequestException,
            ValueError,
            OSError
        ) as error:

            api_errors += 1

            print(
                "Weather request failed:",
                latitude,
                longitude,
                error
            )

            weather_by_coordinate[coordinate] = {
                "error": str(error)
            }

            continue

    weather_by_coordinate[coordinate] = weather_data

    if index % 10 == 0 or index == len(location_groups):

        print(
            "Weather locations processed:",
            index,
            "/",
            len(location_groups)
        )


# Build one weather record per venue and match date
venue_weather_rows = []
weather_lookup = {}

empty_weather = {
    column: "" for column in PARAMETER_COLUMNS.values()
}

for venue_key, dates in venue_dates.items():

    details = venue_details.get(venue_key, {})
    location = location_map.get(venue_key, {})

    try:

        coordinate = (
            round(float(location["latitude"]), 5),
            round(float(location["longitude"]), 5)
        )

    except (ValueError, TypeError, KeyError):

        coordinate = None

    if coordinate is None:

        values = {}
        status = "missing_coordinates"

    else:

        coordinate_weather = weather_by_coordinate.get(
            coordinate, {}
        )

        if "error" in coordinate_weather:

            values = {}
            status = "api_error"

        else:

            for match_date in dates:

                values_for_date = coordinate_weather.get(
                    match_date
                )

                if values_for_date is None:
                    values_for_date = {}

                record_values = {
                    column: values_for_date.get(column, "")
                    for column in PARAMETER_COLUMNS.values()
                }

                weather_record = {
                    "venue_key": venue_key,
                    "venue_id": details.get("venue_id", ""),
                    "venue": details.get("venue", ""),
                    "city": details.get("city", ""),
                    "country": location.get("country", ""),
                    "match_date": match_date,
                    "latitude": location.get("latitude", ""),
                    "longitude": location.get("longitude", ""),
                    "location_precision": location.get(
                        "location_precision", ""
                    ),
                    **record_values,
                    "weather_status": values_for_date.get(
                        "weather_status", "missing_weather_date"
                    ),
                    "weather_source": "NASA POWER",
                    "weather_time_standard": "LST",
                    "spatial_resolution_note": (
                        "Coarse global grid; not an on-site stadium observation"
                    )
                }

                venue_weather_rows.append(weather_record)

                weather_lookup[(venue_key, match_date)] = weather_record

            continue

    # Records with missing location or failed API requests
    for match_date in dates:

        weather_record = {
            "venue_key": venue_key,
            "venue_id": details.get("venue_id", ""),
            "venue": details.get("venue", ""),
            "city": details.get("city", ""),
            "country": location.get("country", ""),
            "match_date": match_date,
            "latitude": location.get("latitude", ""),
            "longitude": location.get("longitude", ""),
            "location_precision": location.get(
                "location_precision", ""
            ),
            **empty_weather,
            "weather_status": status,
            "weather_source": "NASA POWER",
            "weather_time_standard": "LST",
            "spatial_resolution_note": (
                "Coarse global grid; not an on-site stadium observation"
            )
        }

        venue_weather_rows.append(weather_record)

        weather_lookup[(venue_key, match_date)] = weather_record


# Save weather by venue and date
save_csv(
    VENUE_WEATHER_FILE,
    OUTPUT_COLUMNS,
    venue_weather_rows
)


# Connect weather information to each actual match date
match_weather_rows = []

for match in match_date_rows:

    weather = weather_lookup.get(
        (match["venue_key"], match["match_date"])
    )

    if weather is None:
        continue

    match_weather_rows.append({
        "match_id": match["match_id"],
        "venue_key": match["venue_key"],
        "match_date": match["match_date"],
        "venue": match["venue"],
        "city": match["city"],
        **{
            column: weather[column]
            for column in OUTPUT_COLUMNS
            if column not in {
                "venue_key", "venue_id", "venue",
                "city", "match_date"
            }
        }
    })


MATCH_COLUMNS = [
    "match_id",
    "venue_key",
    "match_date",
    "venue",
    "city",
    "country",
    "latitude",
    "longitude",
    "location_precision",
    "temperature_mean_c",
    "temperature_max_c",
    "temperature_min_c",
    "relative_humidity_percent",
    "precipitation_mm_day",
    "wind_speed_10m_m_s",
    "wind_direction_10m_deg",
    "weather_status",
    "weather_source",
    "weather_time_standard",
    "spatial_resolution_note"
]

save_csv(
    MATCH_WEATHER_FILE,
    MATCH_COLUMNS,
    match_weather_rows
)

print("\nHISTORICAL WEATHER INTEGRATION COMPLETED")
print("========================================")
print("Unique weather locations:", len(location_groups))
print("Weather cache hits:", cache_hits)
print("API errors:", api_errors)
print("Venues without coordinates:", missing_locations)
print("Venue-date records:", len(venue_weather_rows))
print("Match-date records:", len(match_weather_rows))
print("Venue weather file:", VENUE_WEATHER_FILE)
print("Match weather file:", MATCH_WEATHER_FILE)
print("Weather cache folder:", CACHE_DIR)
