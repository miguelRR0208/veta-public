# VETA

VETA is a data-intelligence platform built on aggregated public data from Mexico. It brings together statistics from 40 public sources, places them on a map, and runs a rules engine that turns them into short findings, each one traceable to the figure and the source it came from.

> **Public portfolio version.** Every candidate and public figure in the catalogs and test data was replaced with a fictional person, and captured polls were removed. Public data sources (INEGI, IMSS, Banxico, INE and others) and the municipalities of Zacatecas are real. Full Spanish technical notes are in [`docs/README.es.md`](docs/README.es.md).

- **Author:** Miguel Rivera (sole developer)
- **Timeline:** October – December 2026
- **Size:** about 170 commits in the private development repository, 52 architecture decision records, more than 2,500 backend tests and about 500 frontend tests

## What it does

VETA has three functional areas and a findings engine that connects them:

| Module | What it does |
|---|---|
| **Territorial intelligence** | State and municipal indicators (employment, security, public health facilities, economy, population) from INEGI, IMSS, Banxico, CONAPO and other public sources, shown on an interactive map of the 58 municipalities with comparisons and rankings. |
| **Field work** | Planning of visits and tracking of public demands by territory. |
| **Public discourse** | Ingestion of public statements, news and polls; audio transcription; extraction of quoted figures and verification against the official value. |
| **Findings engine** | Rules that cross the three areas and produce sentences such as "the figure changed over time" or "this demand has no public voice yet", each with linked evidence. |
| **Deliverables** | Printable reports and exports. |

## Architecture

- **Hexagonal architecture in 7 modules** (`platform`, `ingestion`, `territorial`, `field`, `discourse`, `findings`, `deliverables`). Each module has `domain`, `application`, `ports` and `adapters` layers, and `import-linter` enforces the boundaries on every check.
- **Medallion data pipeline (bronze → silver → gold).** Each public dataset is downloaded, versioned and validated with `pandera` schemas before it becomes an indicator. Every computed value keeps its lineage back to the source file, and sources with a restrictive license can be withdrawn.
- **Background work** with Django-Q2: scheduled ingestion, nightly recalculation, transcription queue.
- **Security by default:** operator login with password and TOTP, separate database roles for the owner and the app, encrypted backups with a restore test, secrets kept outside the repository, and `gitleaks` in a pre-commit hook.
- **Typed contract between back and front:** the TypeScript API types are generated from the OpenAPI schema and never edited by hand.

## Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.13, Django 5.2, django-ninja, Django-Q2, PostgreSQL 18 + PostGIS 3.6 |
| Data | pandas, geopandas, pyogrio, shapely, pyproj, pandera, openpyxl, pdfplumber |
| Text and audio | trafilatura (news extraction), yt-dlp, faster-whisper (transcription), Tesseract OCR |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS, Radix UI, MapLibre GL + PMTiles, ECharts |
| Quality | pytest + Hypothesis, mypy, ruff, import-linter, Vitest, Playwright with axe accessibility checks |
| Infrastructure | Docker Compose (database, migrations, web, worker, frontend), uv for exact dependency pinning |

## Engineering highlights

- **Human review where it matters.** Automatic extraction (PDF tables, OCR of scanned polls, figures in news) only *proposes* values. A person confirms them before they count, and the system records who did and when.
- **Every number has a source.** Indicators, findings and quoted figures all link to the dataset, page or paragraph they came from.
- **Recorded responses for tests.** External APIs are recorded once and replayed in tests, so the suite runs offline and deterministically.
- **Accessibility tested.** Playwright end-to-end tests run axe on the screens, as part of the local verification script that runs before every push.
- **Decisions are documented.** 52 ADRs cover choices such as the database roles, version pinning, the transcription model and how sources are retired.

## How I worked

I wrote the specifications and the architecture, and used Claude Code with my own agent orchestration to implement it: I split the work into phases, reviewed every change, and caught the model's mistakes before they reached the main branch.

## Run it locally

Requirements: Docker Desktop (with WSL integration on Windows). Clone the repo inside the WSL file system.

```bash
mkdir -p ~/.config/veta && cp .env.example ~/.config/veta/.env && chmod 600 ~/.config/veta/.env
# fill in DJANGO_SECRET_KEY, POSTGRES_PASSWORD, VETA_OWNER_PASSWORD and VETA_APP_PASSWORD

docker compose up -d --build                 # demo: http://127.0.0.1:8000/
docker compose exec web python manage.py crear_operador --usuario <name>          # TOTP QR in the terminal
docker compose exec web python manage.py crear_campana_demo --operador <name>
```

Development mode (Django with reload and Vite): `docker compose -f compose.yaml -f compose.dev.yaml up -d --build`.

Checks before pushing: `bash scripts/instalar-ganchos.sh` once, then `bash scripts/verificar.sh` (backend, frontend, Playwright with axe, and gitleaks).

## Repository layout

| Path | What it is |
|---|---|
| `backend/config/` | Settings per environment, URLs, WSGI |
| `backend/veta/<module>/` | The 7 modules, each with `domain`, `application`, `ports` and `adapters` |
| `backend/catalogos/` | Catalogs: sources, indicators, topics and (fictional) actors |
| `frontend/` | React SPA and its Vitest / Playwright tests |
| `docker/` | Images for the app, the frontend and the database |
| `scripts/` | Local verification and git hooks |
