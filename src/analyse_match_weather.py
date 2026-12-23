
import csv
import math
from collections import defaultdict
from pathlib import Path

DATA_DIR = Path("data/processed")

INPUT_FILE = DATA_DIR / "match_weather_daily.csv"
OUTPUT_FILE = DATA_DIR / "match_weather_summary.csv"


def to_number(value):

    try:
        number = float(value)

        if not math.isfinite(number) or number <= -900:
            return None

        return number

    except (ValueError, TypeError):
        return None


def average(values):

    return round(sum(values) / len(values), 2) if values else ""


def temperature_category(value):

    if value == "":
        return ""

    if value < 20:
        return "cool"

    if value <= 30:
        return "mild"

    return "hot"


def humidity_category(value):

    if value == "":
        return ""

    if value < 40:
        return "low"

    if value <= 70:
        return "moderate"

    return "high"


def precipitation_category(value):

    if value == "":
        return ""

    if value < 0.1:
        return "no_recorded_precipitation"

    return "precipitation_recorded"


def wind_category(value):

    if value == "":
        return ""

    if value < 3:
        return "light"

    if value <= 6:
        return "moderate"

    return "strong"


if not INPUT_FILE.exists():
    raise FileNotFoundError(
        "match_weather_daily.csv not found. Run fetch_weather.py first."
    )


# Read daily weather records and group them by match
weather_by_match = defaultdict(dict)

with INPUT_FILE.open(
    "r", newline="", encoding="utf-8"
) as file:

    reader = csv.DictReader(file)

    for row in reader:

        match_id = row.get("match_id", "").strip()
        match_date = row.get("match_date", "").strip()

        if not match_id or not match_date:
            continue

        # Avoid counting duplicate dates twice
        weather_by_match[match_id][match_date] = row


summary_rows = []

for match_id, daily_records in weather_by_match.items():

    records = list(daily_records.values())

    temperature_values = []
    maximum_temperatures = []
    minimum_temperatures = []
    humidity_values = []
    precipitation_values = []
    wind_values = []
    wind_direction_values = []

    for row in records:

        temperature = to_number(row.get("temperature_mean_c"))
        maximum = to_number(row.get("temperature_max_c"))
        minimum = to_number(row.get("temperature_min_c"))
        humidity = to_number(row.get("relative_humidity_percent"))
        precipitation = to_number(row.get("precipitation_mm_day"))
        wind = to_number(row.get("wind_speed_10m_m_s"))
        direction = to_number(row.get("wind_direction_10m_deg"))

        if temperature is not None:
            temperature_values.append(temperature)

        if maximum is not None:
            maximum_temperatures.append(maximum)

        if minimum is not None:
            minimum_temperatures.append(minimum)

        if humidity is not None:
            humidity_values.append(humidity)

        if precipitation is not None:
            precipitation_values.append(precipitation)

        if wind is not None:
            wind_values.append(wind)

        if direction is not None:
            wind_direction_values.append(direction)

    total_days = len(records)

    # Rainfall statistics require complete daily coverage
    precipitation_complete = (
        total_days > 0 and
        len(precipitation_values) == total_days
    )

    if precipitation_complete:

        precipitation_total = round(
            sum(precipitation_values), 2
        )

        precipitation_mean = round(
            precipitation_total / total_days, 2
        )

        rain_days = sum(
            value >= 0.1 for value in precipitation_values
        )

    else:

        precipitation_total = ""
        precipitation_mean = ""
        rain_days = ""

    # Determine weather coverage
    coverage_counts = {
        "temperature": len(temperature_values),
        "humidity": len(humidity_values),
        "precipitation": len(precipitation_values),
        "wind": len(wind_values)
    }

    if total_days and all(
        count == total_days
        for count in coverage_counts.values()
    ):
        coverage_status = "complete"

    elif any(coverage_counts.values()):
        coverage_status = "partial"

    else:
        coverage_status = "unavailable"

    temperature_mean = average(temperature_values)
    humidity_mean = average(humidity_values)
    wind_mean = average(wind_values)

    # Circular mean for wind direction
    if wind_direction_values:

        sine = sum(
            math.sin(math.radians(value))
            for value in wind_direction_values
        )

        cosine = sum(
            math.cos(math.radians(value))
            for value in wind_direction_values
        )

        wind_direction_mean = round(
            math.degrees(math.atan2(sine, cosine)) % 360,
            2
        )

    else:
        wind_direction_mean = ""

    # Identify the date range
    dates = sorted(daily_records.keys())

    # Retain the main location and venue information
    first = records[0]

    summary_rows.append({
        "match_id": match_id,
        "venue_key": first.get("venue_key", ""),
        "venue": first.get("venue", ""),
        "city": first.get("city", ""),
        "country": first.get("country", ""),
        "match_start_date": dates[0],
        "match_end_date": dates[-1],
        "match_days": total_days,
        "weather_days_available": sum(
            bool(row.get("weather_status") == "ok")
            for row in records
        ),
        "temperature_coverage_days": len(temperature_values),
        "humidity_coverage_days": len(humidity_values),
        "precipitation_coverage_days": len(precipitation_values),
        "wind_coverage_days": len(wind_values),
        "temperature_mean_c": temperature_mean,
        "temperature_max_c": max(maximum_temperatures, default=""),
        "temperature_min_c": min(minimum_temperatures, default=""),
        "humidity_mean_percent": humidity_mean,
        "precipitation_total_mm": precipitation_total,
        "precipitation_mean_mm_day": precipitation_mean,
        "rain_days": rain_days,
        "wind_speed_mean_m_s": wind_mean,
        "wind_direction_mean_deg": wind_direction_mean,
        "temperature_category": temperature_category(
            temperature_mean
        ),
        "humidity_category": humidity_category(
            humidity_mean
        ),
        "precipitation_category": precipitation_category(
            precipitation_mean
        ),
        "wind_category": wind_category(
            wind_mean
        ),
        "weather_coverage_status": coverage_status,
        "weather_window": (
            "single_match_day"
            if total_days == 1
            else "multi_day_match_period_average"
        ),
        "weather_source": "NASA POWER"
    })


columns = [
    "match_id",
    "venue_key",
    "venue",
    "city",
    "country",
    "match_start_date",
    "match_end_date",
    "match_days",
    "weather_days_available",
    "temperature_coverage_days",
    "humidity_coverage_days",
    "precipitation_coverage_days",
    "wind_coverage_days",
    "temperature_mean_c",
    "temperature_max_c",
    "temperature_min_c",
    "humidity_mean_percent",
    "precipitation_total_mm",
    "precipitation_mean_mm_day",
    "rain_days",
    "wind_speed_mean_m_s",
    "wind_direction_mean_deg",
    "temperature_category",
    "humidity_category",
    "precipitation_category",
    "wind_category",
    "weather_coverage_status",
    "weather_window",
    "weather_source"
]

with OUTPUT_FILE.open(
    "w", newline="", encoding="utf-8"
) as file:

    writer = csv.DictWriter(file, fieldnames=columns)
    writer.writeheader()
    writer.writerows(summary_rows)


print("\nMATCH WEATHER SUMMARY COMPLETED")
print("================================")
print("Matches with weather records:", len(summary_rows))
print("Complete weather records:", sum(
    row["weather_coverage_status"] == "complete"
    for row in summary_rows
))
print("Partial weather records:", sum(
    row["weather_coverage_status"] == "partial"
    for row in summary_rows
))
print("Output:", OUTPUT_FILE)
