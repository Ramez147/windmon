# PROGRESS – WindMon

## Stand

| # | Meilenstein | Status |
|---|---|---|
| M0 | Repo-Gerüst, Compose (Postgres + RabbitMQ + Healthchecks), `.env.example`, CI-Skelett | ✅ erledigt |
| M1 | Datenmodell, Alembic, Seed, `migrate`-Service | offen |
| M2 | Pydantic-Validierung (TDD) | offen |
| M3 | Ingestion, DLQ, `POST /ingest`, Simulator (Basis inkl. Backfill) | offen |
| M4 | Preprocessing/Schutzfilter, Celery Beat/Worker | offen |
| M5 | Power-Curve-Analyzer, Events | offen |
| M6 | Diagnostic Engine, Simulator-Szenarien T1–T4 | offen |
| M7 | Backend-API, Dashboard, Nginx-Gateway | offen |
| M8 | Smoke-Test, README, CI, Aufräumen | offen |

### M0 – erledigt
- Git-Repo (`main`), Verzeichnisgerüst nach SPEC §2, `SPEC.md` im Root (vorher `WindMon_SPEC.md`).
- `docker-compose.yml` mit `postgres` und `rabbitmq` (Healthchecks: `pg_isready`, `rabbitmq-diagnostics check_port_connectivity`), benannte Volumes.
- `.env.example` (Infrastruktur und Messaging-Topologie). Fachliche Variablen kommen mit dem Meilenstein dazu, der sie nutzt.
- `backend/`: `pyproject.toml` (ruff, mypy strict, pytest, coverage), `Dockerfile` (Targets `dev`/`runtime`, Build-Context Repo-Root), `app/core/config.py` (pydantic-settings) mit Tests.
- `scripts/check.sh`: ruff, mypy und pytest im Python-3.12-Container.
- `.github/workflows/ci.yml`: Backend-Lint und Tests sowie `docker compose config`.
- Prüfung: `docker compose up -d --wait` → beide Services *healthy*, Management-UI antwortet mit HTTP 200, `scripts/check.sh` grün (5 Tests).

## Offen / später zu klären
- `SIM_TIME_FACTOR` für den Backfill: in M3 so kalibrieren, dass 8 Tage × 4 Turbinen (~277k Samples bei 10 s) die Demo nicht über 5 Min hinaus verzögern.
- Anzahl der Böen pro Tag („mehrmals täglich“): Wert in M6 festlegen und hier eintragen.
- T4: Modell für den Leistungsverlust durch ~8° Pitch-Fehlstellung (M6), als Demo-Annahme dokumentieren.
- Dashboard-Refresh-Intervall (M7).
- GitHub-Remote: kommt später, bis dahin nur lokale Commits. CI läuft erst nach einem Push.

## Entscheidungen

> Alle Entscheidungen unten sind in `SPEC.md` eingearbeitet (Commit „docs: merge planning decisions into SPEC.md“). Die Spec ist die einzige verbindliche Quelle; dieser Abschnitt ist das Protokoll.

### Allgemein / Infrastruktur
- Plan inklusive Zusatz-Service `migrate` (One-Shot: Alembic plus Seed) und Backend-Build-Context = Repo-Root freigegeben.
- Projektordner: `C:\Users\derba\Desktop\windmon`. Dort lag die Spec, und die Session wurde dorthin verschoben. In der Freigabe war `C:\Users\derba\code\windmon` genannt; dieser Ordner existiert nicht.
- Lokal sind Python 3.11 und 3.14 installiert, deshalb laufen alle Checks in Docker mit Python 3.12.
- DB-Treiber: psycopg 3 (`postgresql+psycopg://`).
- LF-Zeilenenden für alle Dateien (`.gitattributes`), damit Shell-Skripte in Linux-Containern laufen.

### Zeit und Simulator (A1, A2, A3, B2, B4, B10, B14)
- **A1:** Event-Time statt Wanduhr. Ein Bin gilt als abgeschlossen, sobald ein Sample mit späterem Bin-Zeitstempel eingetroffen ist (Watermark). Der Validator behält die Zukunftsgrenze von 5 Min gegen die Wanduhr. Retention-Default für `raw_telemetry`: **14 Tage**.
- **A2:** Historischer Backfill von **8 Tagen** beim Start, schnell als Batch über denselben Pfad (RabbitMQ). `SIM_TIME_FACTOR` gilt nur für den Backfill, danach läuft der Simulator in Echtzeit. R4 braucht mindestens 7 Tage Historie, sonst ist R4 „nicht bewertbar“.
- **A3:** Physikalisch korrektes **cos³-Modell** für den Yaw-Verlust, kein künstlicher Faktor. T2 hat **20°** Yaw-Error (cos³(20°) ≈ 0,83, also ~17 % Verlust, Severity low). Das ist eine dokumentierte Demo-Annahme.
- **B2:** `SIM_SAMPLE_INTERVAL_S=10`, im Backend `EXPECTED_SAMPLE_INTERVAL_S=10` (simulierte Zeit).
- **B4:** Sturm-Hysterese im Simulator: Ab Wind > 25 m/s gilt `STOPPED` mit 0 kW. Wiederanlauf erst unter 20 m/s (`SIM_RESTART_WIND_MS`), bis dahin bleibt der Status `STOPPED`. Der Wind-Filter (> cut_out) bleibt zusätzlich und unabhängig vom Status aktiv.
- **B10:** T4 mit Pitch-Fehlstellung (~8°, Leistung entsprechend reduziert), `SIM_TURBINE_COUNT`-Default **4**. T4 wird in M6 zuletzt umgesetzt.
- **B14:** Alles über `.env` konfigurierbar. Im Backfill von 8 Tagen gilt:
  - T3 verliert linear über die 8 Tage bis ~15 %.
  - T2 hat Yaw-Error ab Tag 6.
  - Sturm an Tag 5, Dauer 3 h.
  - Böen sind 3-Minuten-Einbrüche um 30 %, mehrmals täglich.
  - Turbinen ab Nr. 5 sind gesund.

### Datenmodell (A5)
- Alle Bins werden in `telemetry_data` gespeichert. Zusätzliche Spalten: `is_valid` (bool), `filter_reason` (`storm`, `low_wind`, `status`, `fault`, `insufficient_samples`, nullable), `deviation_pct` (nullable).

### Preprocessing (B3)
- `FAULT` wird aus der Analyse gefiltert (`filter_reason=fault`). Eine gemeldete Störung ist keine unerkannte Underperformance.

### Analyse und Events (A4, B5, B6, B7)
- **A4:** Beat aggregiert, danach startet eine Task-Chain Analyse und Diagnose. „< 1 s“ gilt ab „Bin gespeichert“.
- **B5:** Fenster = die letzten N **gültigen und bewertbaren** Bins. Bins mit P_soll < 5 % Nennleistung zählen nicht. Die maximale Lücke im Fenster beträgt 3 Bins (30 Min); bei größerer Lücke wird das Fenster zurückgesetzt.
- **B6:**
  - `deviation_pct` des Events ist das Maximum des Fenster-Mittels über die Laufzeit. Die Severity folgt diesem Maximum, steigt also nur.
  - Geschlossen wird bei Fenster-Mittel < `CLOSE_THRESHOLD_PCT` (Default **10**).
  - Kommen nur gefilterte Bins, bleibt das Event offen. Nach 24 h ohne gültigen Bin wird es automatisch geschlossen.
- **B7:** Untergrenze inklusive: [12, 20) low, [20, 35] medium, > 35 high.

### Diagnose (B8, B9, B11, B12, B13)
- **B8:** Neu diagnostiziert wird beim Eventstart und bei jedem neuen Bin. Die alten `DiagnosticLog`-Einträge des Events werden in einer Transaktion ersetzt.
- **B9:** Streuung = Standardabweichung der Bin-Mittelwerte. Das Diagnose-Fenster umfasst die letzten max(Analysefenster, 3) Bins des Events (`DIAGNOSIS_MIN_BINS=3`). R1 ist erst ab 3 Bins bewertbar.
- **B10:** `EXPECTED_PITCH_BELOW_RATED_DEG=0`, Toleranz 5°.
- **B11:** R3 nutzt den Temperatur-Mittelwert im Diagnose-Fenster. „Leistungsrückgang“ heißt: Das Event existiert, es gibt keine eigene Schwelle.
- **B12:** R4-Trend = lineare Regression der `deviation_pct` gültiger Bins über 7 Tage, Schwelle 0,5 %/Tag (`DIAG_SOILING_TREND_PCT_PER_DAY`). R4 darf als einzige Regel über das Event-Fenster hinausschauen. SPEC §5.3 ist entsprechend angepasst.
- **B13:** Die Konfidenz-Formel richtet sich danach, wie deutlich die Schwelle überschritten wird und wie viele Bins die Regel stützen, begrenzt auf [0, 1]; dokumentiert im Code. Fallback = 0,2. Regeln beeinflussen sich nicht gegenseitig.

### Seed (B1)
- Generische 2-MW-Kennlinie selbst gesetzt (Cut-in 3 m/s, Nennwind 12 m/s, 2000 kW, Schritte von 1 m/s). In Seed und README als „generisch/simuliert“ gekennzeichnet; muss noch vom Nutzer geprüft werden.

### Dashboard (B15)
- Ampel: grün = kein offenes Event, gelb = offenes Event `low`, rot = `medium` oder `high`, grau = seit 30 Min keine Daten.

### Technik (C1–C7, alle wie vorgeschlagen)
- **C1:** P_soll wird beim mittleren Wind des Bins interpoliert.
- **C2:** Rohsamples, die nach der Aggregation ihres Bins ankommen, werden gespeichert, aber nicht neu aggregiert.
- **C3:** Der Validator bekommt die Turbinen-Registry (Existenz, `rated_power_kw`) als Kontext und bleibt damit pure. Consumer und API nutzen einen In-Memory-Cache mit Refresh.
- **C4:** Ungültige Nachrichten werden selbst an `telemetry.dlx` publiziert, mit Header `x-error-reason`, danach ack. Bei vorübergehenden DB-Fehlern gilt `nack(requeue=True)`.
- **C5:** Celery ohne Result-Backend. Die Queue-Tiefe kommt über die RabbitMQ-Management-API.
- **C6:** Das Backend serviert unter `/api/v1`, Nginx reicht `/api/` unverändert durch. Healthcheck auf `/api/v1/health`.
- **C7:** mypy strict für `backend/app` (und Tests), normaler Modus für Simulator und Dashboard.
- **C8:** Noch kein GitHub-Remote, nur lokale Commits.
