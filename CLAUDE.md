# CLAUDE.md – WindMon

Explainable underperformance monitoring for wind turbines (MVP, simulated SCADA data).
Full spec: `SPEC.md` – the **single source of truth** (all planning decisions are merged in).
`PROGRESS.md` tracks status and the decision log; new domain decisions go into `SPEC.md` first.

## Working rules
- Milestones M0–M8 (SPEC §12) one at a time. After each: `scripts/check.sh`, `docker compose up --build`, commit, update `PROGRESS.md`.
- Domain logic (`schemas` validation, `preprocessing`, `analysis`, `diagnostics`) = pure functions, no I/O, written test-first.
- DB, RabbitMQ, FastAPI, Celery are thin adapters around the domain code.
- Never invent domain values. Every threshold comes from `Settings` (`.env`); add new variables to `.env.example` with a German comment when first used.
- Language: code, identifiers, comments, commit messages in English; UI texts, diagnosis texts, README in German.
- Commit locally only (no remote yet).

## Commands
```bash
cp .env.example .env              # once
docker compose up -d --build --wait   # start stack, wait for healthchecks
docker compose ps                 # health status
docker compose down               # stop (add -v to drop volumes)
bash scripts/check.sh             # ruff + ruff format --check + mypy + pytest (Python 3.12 in Docker)
bash scripts/check.sh -k config   # extra args go to pytest
```
Local Python on this machine is 3.11/3.14, so checks run in the `windmon-backend-dev` image (`backend/Dockerfile`, target `dev`).

## Architecture (short)
Simulator → RabbitMQ (`telemetry` → `telemetry.raw`, DLX `telemetry.dlx` → `telemetry.dlq`) → ingestion consumer → `raw_telemetry`.
Celery beat → aggregate closed 10-min bins (event-time watermark) → `telemetry_data` → analyzer → `underperformance_event` → diagnostics → `diagnostic_log`.
Dashboard (Streamlit) → Nginx gateway (:8080) → FastAPI (`/api/v1`) → Postgres.

## Layout
- `backend/app/core` – config (`Settings`, `get_settings()`), logging
- `backend/app/{schemas,models,repositories,ingestion,preprocessing,analysis,diagnostics,tasks,api}` – see SPEC §2
- `backend/Dockerfile` – build context is the **repo root**; targets `dev` and `runtime`
- `db/seed` – turbines + generic (simulated) 2 MW power curve
- `scripts/` – `check.sh`, later `smoke_test.sh`

## Conventions
- Python 3.12, ruff (line length 100), mypy strict over `app` and `tests`.
- Timestamps are always tz-aware UTC (`TIMESTAMPTZ`), UUID primary keys.
- Files use LF line endings (`.gitattributes`).
