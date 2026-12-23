
import csv
import io
import requests
from pathlib import Path

URL = "https://robjhyndman.r-universe.dev/cricketdata/data/player_meta/csv"

OUTPUT_DIR = Path("data/raw/reference")
OUTPUT_FILE = OUTPUT_DIR / "player_metadata_source.csv"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

print("Downloading cricket player metadata...")

response = requests.get(
    URL,
    headers={"User-Agent": "CricketDataPipeline/1.0"},
    timeout=120
)

response.raise_for_status()

content = response.content.decode("utf-8-sig")

reader = csv.DictReader(io.StringIO(content))

required_columns = {
    "cricsheet_id",
    "full_name",
    "batting_style",
    "bowling_style",
    "playing_role"
}

if not reader.fieldnames:
    raise ValueError("Downloaded dataset has no CSV headers.")

missing = required_columns - set(reader.fieldnames)

if missing:
    raise ValueError(
        f"Downloaded CSV is missing columns: {sorted(missing)}"
    )

rows = list(reader)

if not rows:
    raise ValueError("Downloaded metadata dataset is empty.")

with OUTPUT_FILE.open(
    "w", newline="", encoding="utf-8"
) as file:

    writer = csv.DictWriter(
        file,
        fieldnames=reader.fieldnames
    )

    writer.writeheader()
    writer.writerows(rows)

print("\nMETADATA DOWNLOAD COMPLETED")
print("============================")
print("Total metadata records:", len(rows))
print("Available columns:", reader.fieldnames)
print("Saved at:", OUTPUT_FILE)
