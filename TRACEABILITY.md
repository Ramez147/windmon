# Rückverfolgbarkeit: Anforderung → Prüfung

Bezug sind die Abschnitte aus [SPEC.md](SPEC.md). Backend-Pfade sind relativ zu `backend/tests/`, Dashboard-Pfade zu `dashboard/tests/`.

| Anforderung | Automatische Prüfung |
|---|---|
| §3 Datenmodell, Constraints, TIMESTAMPTZ, Migration | `integration/test_schema.py` |
| §3 Seed idempotent, simulierte Kennlinie | `unit/test_seed_parsing.py`, `integration/test_schema.py` |
| §4 Validierung (Grenzen, NaN/Inf, Zeitzone, < 200 ms) | `unit/test_telemetry_validation.py` |
| §4 DLQ mit Fehlergrund, Idempotenz, DB-Ausfall ohne DLQ | `unit/test_ingest_batch.py`, `unit/test_ingest_handler.py`, `integration/test_ingestion.py` |
| §4 `POST /ingest` 202/422 | `integration/test_ingestion.py` |
| §5.1 Schutzfilter, Bins, Watermark | `unit/test_preprocessing.py`, `integration/test_aggregation.py` |
| §5.2 Interpolation, Fenster, Severity, Böe, Zusammenführung, Restart | `unit/test_analysis.py`, `integration/test_analysis_job.py` |
| §5.3 Regeln R1–R4, Fallback, Konfidenz, Texte | `unit/test_diagnostics.py`, `integration/test_diagnosis_job.py` |
| §6 Lese-API, Ampel, Backfill-Flag, Teilergebnis, 404/422 | `unit/test_api_status.py`, `integration/test_read_api.py` |
| §7 Simulator-Szenarien, Determinismus, Zeitgeber | `simulator/tests/test_model.py`, `test_scenarios.py`, `test_clock.py` |
| §8 Lade-, Leer- und Fehlerzustände, Filter in der URL | `unit/views.test.tsx`, `e2e/mocked.spec.ts` |
| §8 API-Client und deutsche Formate | `unit/lib.test.ts` |
| §8 Selbstheilung ohne Neuladen | `e2e/mocked.spec.ts` |
| §8 360 px ohne seitliches Scrollen, keine Konsolenfehler | `e2e/mocked.spec.ts`, `e2e/stack.spec.ts` |
| §8 API-Typen aktuell | `dashboard/scripts/check-api-types.mjs`, Schema-Vergleich in `scripts/check.sh` und CI |
| §8 Einstellungen zur Laufzeit | `scripts/test_runtime_config.sh` |
| §9 `.env.example` vollständig | `scripts/check_env.py` |
| §10 Smoke-Test (a) bis (d), Seiten, gleicher Origin | `scripts/smoke_test.sh`, `e2e/stack.spec.ts` |
| §11 Start aus frischem Klon | `scripts/fresh_clone_test.sh` |

## Manuell geprüft

Diese Prüfungen laufen nicht automatisch. Die Ergebnisse stehen in `PROGRESS.md`:

| Prüfung | Stand |
|---|---|
| Kill-Tests (Ingestion, Worker, Analyse, Diagnose) | M3–M6c |
| Falschalarm-Test mit gesunden Turbinen | M5 |
| Robustheit über 6 Startzeiten | M6c |
| Backend-Ausfall im Browser, Kaltstart, Lighthouse, Bundle-Größen | Next.js-Umbau |
