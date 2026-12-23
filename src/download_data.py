import requests
import zipfile
from pathlib import Path

URL = "https://cricsheet.org/downloads/all_json.zip"

ZIP_PATH = Path("data/raw/cricsheet_all.zip")
MATCH_DIR = Path("data/raw/all_matches")

MATCH_DIR.mkdir(parents=True, exist_ok=True)
ZIP_PATH.parent.mkdir(parents=True, exist_ok=True)

if ZIP_PATH.exists() and ZIP_PATH.stat().st_size > 0:
    print("Dataset already downloaded.")
else:
    print("Downloading IPL cricket data...")

    response = requests.get(URL, stream=True, timeout=120)
    response.raise_for_status()

    with ZIP_PATH.open("wb") as file:
        for chunk in response.iter_content(chunk_size=1024 * 1024):
            if chunk:
                file.write(chunk)

    print("Download completed!")

print("Extracting JSON files...")

with zipfile.ZipFile(ZIP_PATH, "r") as archive:
    json_files = [
        name for name in archive.namelist()
        if name.lower().endswith(".json")
    ]

    for name in json_files:
        file_path = MATCH_DIR / Path(name).name
        file_path.write_bytes(archive.read(name))

print("Extraction completed!")
print("Total JSON match files:", len(json_files))
print("Saved in:", MATCH_DIR)