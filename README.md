# Find Suntory Whisky

Local macOS monitor for recent Tokyo purchase or availability reports for:

- `白州` / Hakushu
- `響` / Hibiki
- `山崎` / `山﨑` / Yamazaki

## Start

```bash
./start
```

The service creates `.venv`, installs dependencies, runs one crawl immediately, then repeats every 30 minutes.

When a match is found, macOS shows a notification with the product, location, short summary, and URL. The same alert is also printed in the terminal.

## Test One Run

```bash
./start --once --notify console
```

## Configuration

Sources live in `config/sources.yml`.

The default sources watch Yahoo Japan real-time search pages for purchase and Tokyo-location language around `白州`, `響`, and `山崎` / `山﨑`.

## Data

Runtime data is stored in `data/whisky_alerts.sqlite3`.

The database keeps:

- seen URLs, so duplicate posts do not alert again
- sent alerts
- crawl run summaries

## Tests

```bash
PYTHONPATH=src .venv/bin/python -m pytest -q
```

