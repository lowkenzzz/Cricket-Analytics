
import csv
from pathlib import Path

REFERENCE_DIR = Path("data/raw/reference")

OUTPUT_FILE = REFERENCE_DIR / "pitch_reports.csv"
GUIDE_FILE = REFERENCE_DIR / "pitch_reports_guide.txt"

REFERENCE_DIR.mkdir(parents=True, exist_ok=True)

COLUMNS = [
    "report_id",
    "match_id",
    "report_type",
    "grass_cover",
    "pitch_moisture",
    "pitch_quality",
    "outfield_conditions",
    "pace_assistance",
    "spin_assistance",
    "batting_conditions",
    "source_name",
    "source_url",
    "source_published_date",
    "accessed_date",
    "source_confidence",
    "notes"
]

if OUTPUT_FILE.exists():

    print("Pitch report file already exists.")
    print("Existing entries will not be overwritten.")

else:

    with OUTPUT_FILE.open(
        "w", newline="", encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=COLUMNS
        )

        writer.writeheader()

    print("Created:", OUTPUT_FILE)


guide = """
CRICKET PITCH REPORT DATA ENTRY GUIDE
=====================================

1. report_id:
   Unique identifier for every report.

2. match_id:
   Exact match ID from data/processed/matches.csv.

3. report_type:
   pre_match, match_day, post_match.

4. grass_cover:
   barren, normal, green, unknown.

5. pitch_moisture:
   very_dry, dry, normal, moist, unknown.

6. pitch_quality:
   normal, delayed, deteriorating, slow, low, unknown.

7. outfield_conditions:
   slow, normal, fast, unknown.

8. pace_assistance:
   low, medium, high, unknown.

9. spin_assistance:
   low, medium, high, unknown.

10. batting_conditions:
    difficult, normal, easy, unknown.

11. source_name:
    Name of the board, tournament, broadcaster,
    licensed provider or publication.

12. source_url:
    HTTPS URL of the original report.

13. source_published_date:
    Date in YYYY-MM-DD format, if known.

14. accessed_date:
    Date in YYYY-MM-DD format when the report was checked.

15. source_confidence:
    official_board,
    official_tournament,
    licensed_provider,
    broadcaster,
    reputable_media,
    other.

16. notes:
    Short factual paraphrase of the source.
    Do not copy entire articles.

IMPORTANT:
- Use one curated report per match initially.
- Never invent missing pitch attributes.
- Use unknown when a field is not reported.
- Keep the original source URL.
- Do not confuse venue history with actual match-day conditions.
"""

GUIDE_FILE.write_text(guide.strip(), encoding="utf-8")

print("Created:", GUIDE_FILE)
print("\nPitch-report template preparation completed.")
