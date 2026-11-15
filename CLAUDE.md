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
- Remote: `origin` (GitHub). Push only when the user asks; dashboard rewrite lives on `feature/nextjs-dashboard`, merge only after the user's okay.

## Commands
```bash
cp .env.example .env              # once
docker compose up -d --build --wait   # start stack, wait for healthchecks
docker compose ps                 # health status
docker compose down               # stop (add -v to drop volumes)
bash scripts/check.sh             # backend + simulator: ruff, format check, mypy, pytest
bash scripts/check.sh -m "not integration"   # extra args go to backend pytest
docker compose --profile dev run --rm sim-tests pytest   # simulator tests only
docker compose --profile dev run --rm --build web-tests   # dashboard: eslint, tsc, API types, vitest
docker compose --profile dev run --rm --build web-e2e npx playwright test --project=mocked  # browser tests, mocked API
bash scripts/smoke_test.sh [--fresh]   # stack smoke test incl. Playwright stack run (--fresh = down -v first)
bash scripts/test_runtime_config.sh    # same dashboard image, two DASHBOARD_REFRESH_S values, no rebuild
python scripts/export_openapi.py       # refresh dashboard/openapi/openapi.json after API changes, then `npm run gen:api`
# UI: http://localhost:8080 (gateway), API docs: http://localhost:8080/api/docs
docker compose logs -f simulator ingestion   # backfill progress / ingestion totals
docker compose logs -f worker beat           # aggregation runs, analysis stub
docker compose exec worker celery -A app.tasks.celery_app call windmon.aggregate_closed_bins
docker compose exec worker celery -A app.tasks.celery_app call windmon.cleanup_raw_telemetry
docker compose exec worker celery -A app.tasks.celery_app call windmon.analyze_turbine --args='["<turbine-uuid>"]'
# Fast backfill for experiments: SIM_BACKFILL_DAYS=0.1 in .env, then `docker compose up -d simulator`
# DLQ / queue counts: http://localhost:15672 (user/pass from .env). Postgres/backend are not exposed: use `docker compose exec postgres psql ...`
docker compose --profile dev run --rm tests ruff format .            # auto-format
docker compose --profile dev run --rm tests alembic revision --autogenerate -m "msg"
docker compose run --rm migrate   # migrate to head + idempotent seed (also runs on `up`)
```
Local Python on this machine is 3.11/3.14, so checks run in the compose service `tests`
(profile `dev`, image `windmon-backend-dev`, `./backend` bind-mounted, Postgres started automatically).
In Git Bash prefix docker commands that pass container paths with `MSYS_NO_PATHCONV=1`.
Integration tests create and drop a throwaway database `<POSTGRES_DB>_test_<hex>` per session;
messaging tests declare uniquely prefixed exchanges/queues per test (`test-<hex>.*`) and delete them.
Integration tests share one DB per session: assert on deltas or unique keys, not absolute row counts.

## Architecture (short)
Simulator → RabbitMQ (`telemetry` → `telemetry.raw`, DLX `telemetry.dlx` → `telemetry.dlq`) → ingestion consumer → `raw_telemetry`.
Celery beat → aggregate closed 10-min bins (event-time watermark) → `telemetry_data` → analyzer → `underperformance_event` → diagnostics → `diagnostic_log`.
Browser → Nginx gateway (:8080): `/` → dashboard (Next.js, `dashboard/src`, internal :3000), `/api/` → FastAPI (`/api/v1`) → Postgres. The browser calls the API same-origin (no CORS). The dashboard never touches the DB, gets no DB env vars and has no DB packages. Runtime settings are read per request in the root layout (no `NEXT_PUBLIC_*`). Dev images copy sources (no bind mount): pass `--build` after edits. API types (`src/lib/api-types.ts`) are generated; CI fails if stale.

## Layout
- `backend/app/core` – config (`Settings`, `get_settings()`), logging, `db.py` (engine, retry), `enums.py`
- `backend/app/models` – SQLAlchemy models; enums stored as VARCHAR + CHECK, naming convention in `base.py`
- `backend/app/seed` – pure seed parser + idempotent loader; `app/migrate.py` = `migrate` service entrypoint
- `backend/app/schemas/telemetry.py` – pure validator; context = turbine registry + clock + limits
- `backend/app/ingestion` – `topology.py`, `batch.py` (pure classify), `consumer.py` (`BatchHandler`: insert → DLQ → ack; transient DB error → nack requeue + backoff), `registry.py` (cache)
- `backend/app/api` – FastAPI app factory (`main.py`), `POST /api/v1/ingest/telemetry`, health
- `backend/app/core/heartbeat.py` – file heartbeat for healthchecks of non-HTTP services
- `simulator/windsim` – `clock.py` (one time base: backfill → live), `model.py` (healthy physics), `malformed.py`, `publisher.py` (confirms). Topology must match `backend/app/ingestion/topology.py`.
- `backend/app/preprocessing` – PURE: `filters.py`, `aggregation.py` (bins, watermark `pending_range`)
- `backend/app/tasks` – `aggregation.py` (DB job, advisory lock, per-turbine transactions), `celery_app.py` (queues `windmon.aggregation|analysis|maintenance` on exchange `windmon.tasks`), `tasks.py` (thin Celery tasks), `beat.py` (heartbeat scheduler). Exactly one beat instance.
- `backend/app/analysis` – PURE: `power_curve.py` (interpolation, deviation), `analyzer.py` (state machine `step` incl. merge/reopen via `last_closed`, `rebuild_window`, severity)
- `backend/app/tasks/analysis.py` – one transaction per run: per-turbine advisory xact lock, state rebuilt from DB, bins with `analyzed_at IS NULL` in event-time order
- `backend/app/diagnostics` – PURE: `rules.py` (R1–R4, confidence formula), `engine.py` (findings by confidence, fallback), `texts.py` (German sentences, decimal comma)
- `backend/app/tasks/diagnosis.py` – one transaction, same per-turbine lock as analysis (`lock_turbine`), replaces DiagnosticLog rows only if the result changed
- Simulator scenarios: `windsim/model.py` (T2 yaw, T3 soiling, T4 pitch, storm, gusts); offline what-if runs can reuse the pure backend functions (see PROGRESS M6)
- `backend/Dockerfile` – build context is the **repo root**; targets `dev` and `runtime`
- `db/seed` – turbines + generic (simulated) 2 MW power curve
- `scripts/` – `check.sh`, later `smoke_test.sh`
- `deploy/` – single-server production setup (Caddy HTTPS override, server setup, `.env` generator, German guide `deploy/README.md`)

## Conventions
- Python 3.12, ruff (line length 100), mypy strict over `app` and `tests` (simulator: non-strict, typed defs).
- Async code (consumer, API, simulator) uses aio-pika; blocking DB calls go through `asyncio.to_thread`.
- Performance: 8-day backfill ≈ 277k messages; measure before optimizing (see PROGRESS M3 numbers).
- Timestamps are always tz-aware UTC (`TIMESTAMPTZ`), UUID primary keys.
- Files use LF line endings (`.gitattributes`).
