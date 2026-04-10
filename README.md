# Site Health Monitor

Simple, production-ready MVP for daily availability checks of a single website.

The tool:

- refreshes local snapshots of `robots.txt` and `sitemap.xml` before each run
- loads URLs from `sitemap.xml` or a sitemap index
- supports nested sitemaps
- optionally respects `robots.txt`
- checks page availability with retries and redirect tracking
- stores every run in SQLite
- compares the current run with the previous completed run
- writes a plain-text report into `reports/YYYY-MM-DD_HH-MM-SS/report.txt`
- is ready for daily cron execution

This project intentionally does not include browser rendering, image checks, email alerts, Telegram alerts, or any other notification channel.

## Requirements

- Python 3.11+
- Local or VPS environment without Docker

## Quick Start

One command for the whole process:

```bash
./run_site_health.sh
```

What this command does automatically:

- creates `.env` from `.env.example` if needed
- creates `.venv` if needed
- installs dependencies if needed
- initializes SQLite if needed
- starts the site check

If you want to call the CLI through the same bootstrap script, you can also use:

```bash
./run_site_health.sh list-runs
./run_site_health.sh show-config
./run_site_health.sh print-last-report
```

## Installation

1. Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Copy the example environment file:

```bash
cp .env.example .env
```

## Configuration

Fill `.env` with your real values:

```env
BASE_DOMAIN=rusavtomatika.com
ALLOWED_DOMAINS=rusavto.moisait.net
SITEMAP_URLS=https://www.rusavtomatika.com/sitemap.xml,https://www.rusavto.moisait.net/sitemap.xml
ROBOTS_URLS=https://www.rusavtomatika.com/robots.txt,https://www.rusavto.moisait.net/robots.txt
START_SITEMAP_URL=https://www.rusavtomatika.com/sitemap.xml
ROBOTS_URL=https://www.rusavtomatika.com/robots.txt
METADATA_DIR=./data/metadata
DATABASE_PATH=./data/site_health.db
REPORTS_DIR=./reports
USER_AGENT=SiteHealthBot/1.0
REQUEST_TIMEOUT_SECONDS=10
MAX_RETRIES=2
MAX_REDIRECTS=5
RESPECT_ROBOTS=true
MAX_CONCURRENCY=10
SLOW_RESPONSE_THRESHOLD_MS=3000
ALLOWLIST_PATH=./config/allowlist.txt
DENYLIST_PATH=./config/denylist.txt
LOGS_DIR=./logs
VERIFY_SSL=true
```

Notes:

- `SITEMAP_URLS` and `ROBOTS_URLS` are the source URLs used to refresh local snapshots before each run.
- The checker refreshes metadata from both source domains and merges all in-scope URLs into one run.
- Refreshed files are stored in `METADATA_DIR`, by default in `data/metadata/`.
- `BASE_DOMAIN` is used to keep only in-scope URLs.
- `ALLOWED_DOMAINS` lets you explicitly include the second site domain, for example `rusavto.moisait.net`.
- `ALLOWLIST_PATH` and `DENYLIST_PATH` support simple glob-style filters.
- `RESPECT_ROBOTS=true` enables filtering with `robots.txt`.
- `MAX_REDIRECTS` controls when a redirect chain becomes an error.

## Initialize the Database

```bash
python -m site_health init-db
```

## First Run

Simplest option:

```bash
./run_site_health.sh
```

Manual option:

```bash
python -m site_health run
```

During the run, the CLI prints progress from `0%` to `100%`, so you can see how far the check has progressed.

## CLI Commands

```bash
python -m site_health init-db
python -m site_health run
python -m site_health list-runs
python -m site_health show-config
python -m site_health print-last-report
```

The same commands through the bootstrap script:

```bash
./run_site_health.sh
./run_site_health.sh init-db
./run_site_health.sh list-runs
./run_site_health.sh show-config
./run_site_health.sh print-last-report
```

## Report Contents

Each run creates `reports/YYYY-MM-DD_HH-MM-SS/report.txt` with:

- domain
- run timestamp
- checked pages count
- errors count
- new errors count
- fixed count
- still broken count
- sections for:
  - new errors
  - still broken
  - fixed since last run
  - slow pages
  - non-HTML responses

## Cron

Example daily cron entry:

```cron
0 3 * * * cd /path/to/project && /path/to/project/run_site_health.sh >> /path/to/project/logs/cron.log 2>&1
```

## Testing

Run the basic test suite with:

```bash
python -m unittest discover -s tests
```

## Project Structure

```text
site_health/
  __init__.py
  __main__.py
  cli.py
  config.py
  logging_setup.py
  db.py
  models.py
  sitemap.py
  robots.py
  fetcher.py
  page_checker.py
  diffing.py
  reporting.py
  runner.py
config/
  settings.py
  allowlist.txt
  denylist.txt
tests/
data/
reports/
logs/
.env.example
requirements.txt
README.md
```

## Limitations

- Single-site MVP only
- HTML page checks only
- No image checks
- No browser rendering
- No JS execution
- No alerts or notification channels
- No screenshot capture

## Roadmap

- image checks
- email alerts
- telegram alerts
- Playwright mode
