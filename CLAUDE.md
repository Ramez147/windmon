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
bash scripts/check.sh             # ruff + ruff format --check + mypy + pytest (unit + integration)
bash scripts/check.sh -m "not integration"   # extra args go to pytest
docker compose --profile dev run --rm tests ruff format .            # auto-format
docker compose --profile dev run --rm tests alembic revision --autogenerate -m "msg"
docker compose run --rm migrate   # migrate to head + idempotent seed (also runs on `up`)
```
Local Python on this machine is 3.11/3.14, so checks run in the compose service `tests`
(profile `dev`, image `windmon-backend-dev`, `./backend` bind-mounted, Postgres started automatically).
In Git Bash prefix docker commands that pass container paths with `MSYS_NO_PATHCONV=1`.
Integration tests create and drop a throwaway database `<POSTGRES_DB>_test_<hex>` per session.

## Architecture (short)
Simulator → RabbitMQ (`telemetry` → `telemetry.raw`, DLX `telemetry.dlx` → `telemetry.dlq`) → ingestion consumer → `raw_telemetry`.
Celery beat → aggregate closed 10-min bins (event-time watermark) → `telemetry_data` → analyzer → `underperformance_event` → diagnostics → `diagnostic_log`.
Dashboard (Streamlit) → Nginx gateway (:8080) → FastAPI (`/api/v1`) → Postgres.

## Layout
- `backend/app/core` – config (`Settings`, `get_settings()`), logging, `db.py` (engine, retry), `enums.py`
- `backend/app/models` – SQLAlchemy models; enums stored as VARCHAR + CHECK, naming convention in `base.py`
- `backend/app/seed` – pure seed parser + idempotent loader; `app/migrate.py` = `migrate` service entrypoint
- `backend/app/{schemas,models,repositories,ingestion,preprocessing,analysis,diagnostics,tasks,api}` – see SPEC §2
- `backend/Dockerfile` – build context is the **repo root**; targets `dev` and `runtime`
- `db/seed` – turbines + generic (simulated) 2 MW power curve
- `scripts/` – `check.sh`, later `smoke_test.sh`

## Conventions
- Python 3.12, ruff (line length 100), mypy strict over `app` and `tests`.
- Timestamps are always tz-aware UTC (`TIMESTAMPTZ`), UUID primary keys.
- Files use LF line endings (`.gitattributes`).
