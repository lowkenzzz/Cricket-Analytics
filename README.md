
# Cricket Analytics Data Pipeline

A Python-based cricket data engineering and analytics project that collects, processes, enriches and stores cricket match information.

## Features

- Cricket match and player data collection using Cricsheet.
- Ball-by-ball delivery extraction.
- Data cleaning and validation.
- Batting and bowling statistics.
- Venue-specific player statistics.
- Historical venue scoring and wicket analysis.
- Pace and spin bowling comparisons.
- Historical weather enrichment using NASA POWER.
- Player performance analysis under different weather conditions.
- Bowling-style metadata enrichment.
- Source-linked pitch-report ingestion.
- SQLite database storage.
- FastAPI endpoints for application integration.

## Technology Stack

- Python
- Pandas
- Requests
- SQLite
- FastAPI
- Uvicorn
- CSV and JSON

## Requirements

- Python 3.11 or newer.
- Linux, Windows or macOS.
- Sufficient storage for cricket data and database files.

## Installation

Clone or extract the project.

Create a virtual environment:

```bash
python3 -m venv .venv
```

Activate it:

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

## Existing Database

The project includes a SQLite database:

`database/cricket_analytics.db`

To verify it:

```bash
python src/inspect_database.py
```

To access the database search interface:

```bash
python src/query_cricket.py
```

## Run the API

Start the API:

```bash
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

API documentation:

http://127.0.0.1:8000/docs

Health endpoint:

http://127.0.0.1:8000/health

## Run the Pipeline

Run the complete pipeline:

```bash
python main.py
```

Use existing downloaded cricket data:

```bash
python main.py --skip-download
```

Use existing weather records:

```bash
python main.py --skip-weather
```

Use existing player metadata:

```bash
python main.py --skip-metadata-download
```

Rebuild the database from existing processed CSV files:

```bash
python main.py --database-only
```

## API Endpoints

| Endpoint | Purpose |
|---|---|
| GET /health | Database health |
| GET /players | Search players |
| GET /players/{player_id} | Player information and statistics |
| GET /player-vs-bowling-style | Player performance against bowling styles |
| GET /player-weather-performance | Batting under weather conditions |
| GET /player-weather-bowling | Bowling under weather conditions |
| GET /player-venue-batting | Batting at individual grounds |
| GET /player-venue-bowling | Bowling at individual grounds |
| GET /venues | Search cricket venues |
| GET /venue-profiles | Historical venue behaviour |
| GET /venue-pace-spin | Pace and spin comparisons |
| GET /matches/{match_id}/weather | Historical match weather |
| GET /matches/{match_id}/pitch-report | Source-linked pitch report |

## Data Sources

- Cricsheet: Cricket match and ball-by-ball records.
  https://cricsheet.org/

- NASA POWER: Historical meteorological information.
  https://power.larc.nasa.gov/

- Cricketdata player metadata: Player identifiers and playing styles.
  https://github.com/robjhyndman/cricketdata

- Open-Meteo Geocoding: Venue city coordinate lookup.
  https://open-meteo.com/

## Important Data Limitations

- The database covers the available Cricsheet archive, not every cricket match worldwide.
- Player metadata coverage is incomplete.
- Historical weather values are daily grid-based estimates, not stadium sensor observations.
- Venue behaviour indicators are calculated from historical match outcomes.
- Actual pitch reports are available only when genuine source records are supplied.
- Missing values are not automatically interpreted as zero.
- The analytics show historical associations and do not establish causation.

## Project Structure

```text
cricket-data-pipeline/
├── api/
├── database/
├── data/
│   ├── raw/
│   └── processed/
├── outputs/
├── src/
├── main.py
├── requirements.txt
└── README.md
```

## License and Attribution

Check the individual source licences and usage terms before redistribution or commercial use. Retain the required Cricsheet attribution and comply with the applicable weather and metadata source conditions.
