# PROGRESS – WindMon

## Stand

| # | Meilenstein | Status |
|---|---|---|
| M0 | Repo-Gerüst, Compose (Postgres + RabbitMQ + Healthchecks), `.env.example`, CI-Skelett | ✅ erledigt |
| M1 | Datenmodell, Alembic, Seed, `migrate`-Service | ✅ erledigt |
| M2 | Pydantic-Validierung (TDD) | ✅ erledigt |
| M3 | Ingestion, DLQ, `POST /ingest`, Simulator (Basis inkl. Backfill) | ✅ erledigt |
| M4 | Preprocessing/Schutzfilter, Celery Beat/Worker | ✅ erledigt |
| M5 | Power-Curve-Analyzer, Events | ✅ erledigt |
| M6 | Diagnostic Engine, Simulator-Szenarien T1–T4 | ✅ erledigt; M6b Böen 15 % und Laufzeit; M6c Zusammenführungsregel |
| M7 | Backend-API, Dashboard, Nginx-Gateway | ✅ erledigt |
| M8 | Smoke-Test, README, CI, Aufräumen | offen |

### M0 – erledigt
- Git-Repo (`main`), Verzeichnisgerüst nach SPEC §2, `SPEC.md` im Root (vorher `WindMon_SPEC.md`).
- `docker-compose.yml` mit `postgres` und `rabbitmq` (Healthchecks: `pg_isready`, `rabbitmq-diagnostics check_port_connectivity`), benannte Volumes.
- `.env.example` (Infrastruktur und Messaging-Topologie). Fachliche Variablen kommen mit dem Meilenstein dazu, der sie nutzt.
- `backend/`: `pyproject.toml` (ruff, mypy strict, pytest, coverage), `Dockerfile` (Targets `dev`/`runtime`, Build-Context Repo-Root), `app/core/config.py` (pydantic-settings) mit Tests.
- `scripts/check.sh`: ruff, mypy und pytest im Python-3.12-Container.
- `.github/workflows/ci.yml`: Backend-Lint und Tests sowie `docker compose config`.
- Prüfung: `docker compose up -d --wait` → beide Services *healthy*, Management-UI antwortet mit HTTP 200, `scripts/check.sh` grün (5 Tests).

### M1 – erledigt
- SQLAlchemy-2-Modelle (`app/models/`): `turbine`, `power_curve_point`, `raw_telemetry`, `telemetry_data` (mit `is_valid`, `filter_reason`, `deviation_pct`, `sample_count`, `yaw_error_deg`), `underperformance_event` (mit `end_time`, `status`), `diagnostic_log`. Alle Zeitstempel `TIMESTAMPTZ`, UUID-PKs mit `gen_random_uuid()`.
- Aufzählungen als `VARCHAR` + `CHECK` (`app/core/enums.py`). Weitere DB-Constraints:
  - `is_valid` ⇔ `filter_reason IS NULL`
  - `deviation_pct` nur an gültigen Bins
  - `open` ⇔ `end_time IS NULL`, `end_time ≥ start_time`
  - partieller Unique-Index „ein offenes Event pro Turbine“
  - `confidence_score` in [0, 1]
  - `cut_in < cut_out`, `rated_power_kw > 0`
- Alembic-Revision `3559814b6653` (initial schema). Per Autogenerate erzeugt und von Hand geprüft; ein Test stellt sicher, dass Modelle und Migration übereinstimmen.
- Seed (`db/seed/`): `turbines.json` mit T1–T4 und festen UUIDs `00000000-0000-4000-8000-00000000000N`, dazu `power_curve_2mw.csv` (generisch/simuliert, 13 Stützpunkte 0–12 m/s).
  - Der Parser (`app/seed/parsing.py`) ist pure und test-first entwickelt.
  - Der Loader fügt mit `ON CONFLICT DO NOTHING` ein und ändert bestehende Zeilen nie.
- Service `migrate` (`python -m app.migrate`): wartet mit exponentiellem Backoff auf die DB, migriert auf `head` und seedet.
- Dev-Service `tests` (Profil `dev`). `scripts/check.sh` startet Postgres und führt Unit- und Integrationstests aus. Im CI läuft Postgres als Service-Container.
- Prüfung:
  - `migrate` Lauf 1: 4 Turbinen, 52 Kennlinienpunkte, Exit 0.
  - Lauf 2: 0 eingefügt, Inhalt identisch (MD5), Exit 0.
  - `scripts/check.sh` grün: 53 Tests, 94 % Coverage. Die Integrationstests decken Unique, FKs, CHECKs, ein offenes Event pro Turbine, TIMESTAMPTZ, Downgrade/Upgrade und Seed-Idempotenz ab.
- Kennlinie vom Nutzer geprüft und freigegeben.

### M2 – erledigt
- `app/schemas/telemetry.py`: `validate_telemetry(raw_json, ValidationContext) -> TelemetryMessage`, wirft `TelemetryValidationError`. Der Fehlergrund (`reason`) ist einzeilig und kann so als DLQ-Header `x-error-reason` dienen.
- Pure: Der `ValidationContext` enthält Turbinen-Registry (`TurbineInfo.rated_power_kw`), aktuelle Uhrzeit und `ValidationLimits`. Die Grenzwerte kommen aus den Settings (`VALIDATION_*` in `.env.example`). Ohne Kontext lässt sich keine Nachricht bauen.
- Streng: `extra="forbid"`, `strict=True` (kein `"8.2"` → float, kein `true` → float; Ganzzahlen sind erlaubt), `allow_inf_nan=False`. Der Zeitstempel muss ein ISO-8601-String mit Zeitzone sein (keine Unix-Zahl, kein reines Datum); er wird nach UTC normalisiert.
- Die Prüfungen laufen pro Feld, damit alle Fehler einer Nachricht gemeinsam gemeldet werden.
- Grenzen sind inklusive:
  - Zeitstempel genau +5 Min ist gültig, 1 µs darüber ungültig.
  - 2400 kW (= 1,2 × 2000) ist gültig, 2400,001 kW ungültig.
  - Die Leistungsobergrenze gilt pro Turbine. Bei unbekannter Turbine wird nur die Untergrenze geprüft, der Fehler wird an `turbine_id` gemeldet.
- Für Zeitstempel in der Vergangenheit gibt es keine Untergrenze (Backfill über 8 Tage).
- Prüfung: 75 Validator-Tests, darunter alle Fälle aus SPEC §10 sowie NaN/±Infinity/1e400 als JSON-Token pro Feld, naive Zeitzone, 5-Min-Grenze, 1,2-×-Grenze, unbekannte Felder und Zeitdauer < 200 ms. `scripts/check.sh` grün: 128 Tests, `schemas/telemetry.py` 100 % Coverage. `docker compose up --build` grün.

### M3 – erledigt
- **Topologie** (`app/ingestion/topology.py`, identisch in `simulator/windsim/publisher.py`): `telemetry` (direct) → `telemetry.raw` (durable, `x-dead-letter-exchange=telemetry.dlx`); `telemetry.dlx` (fanout) → `telemetry.dlq`. Routing-Key `telemetry.raw`. Alle Nachrichten persistent; Publisher Confirms und `mandatory=True`.
- **Consumer** (`python -m app.ingestion.consumer`), Ablauf pro Batch (500 Nachrichten oder 0,5 s, Prefetch 1000):
  1. reine Klassifizierung (`batch.py`)
  2. `executemany`-Insert mit `ON CONFLICT DO NOTHING` in einer Transaktion
  3. ungültige Nachrichten selbst an die DLX, Header `x-error-reason` und `x-error-source`
  4. `ack(multiple=True)`
- **Fehlerfälle im Consumer:**
  - DB nicht erreichbar: `nack(requeue=True)` für den Batch, dann exponentieller Backoff von 1 bis 15 s. Nichts geht in die DLQ. Weil der Insert vor dem Dead-Lettering läuft, entstehen nach einem Requeue keine doppelten DLQ-Einträge.
  - Nicht-transienter DB-Fehler: Einzelzeilen-Fallback, nur die betroffene Zeile geht in die DLQ.
  - Turbinen-Registry: Cache mit Refresh alle 60 s. Schlägt der Refresh fehl, bleibt der letzte Stand erhalten.
  - Healthcheck über eine Heartbeat-Datei.
- **API** (`uvicorn --factory app.api.main:create_app`, Port 8000):
  - `POST /api/v1/ingest/telemetry`: gültig → 202 und Publish in dieselbe Queue; ungültig → 422 mit Fehlerliste und in die DLQ (`x-error-source=api`); Broker weg → 503.
  - `GET /api/v1/health`. OpenAPI unter `/api/docs`.
- **Simulator** (`simulator/`, Paket `windsim`):
  - Ein Zeitgeber für Backfill und Live (`clock.py`). Der Backfill startet ab `now − SIM_BACKFILL_DAYS` auf dem 10-s-Raster, danach läuft der Simulator in Echtzeit.
  - Gesundes, deterministisches Windmodell (Ornstein-Uhlenbeck-Prozess plus Tagesgang plus Abweichung je Turbine). Sturm-Hysterese ist bereits enthalten.
  - Malformed-Nachrichten kommen zusätzlich zu den regulären Samples (eigener Zufallsgenerator), damit der gültige Datenstrom vollständig bleibt.
- **Messwerte (Stack, frisches Volume, 8 Tage, 4 Turbinen):**
  - Lauf 1, mit Multi-Row-Insert und ohne Ausfall: Backfill in 138 s veröffentlicht, Queue nach 4:13 min leer.
  - Messung: Der Insert kostete 149 ms pro 500 Zeilen, mit `executemany` sind es 73 ms. Umgestellt.
  - Lauf 2, mit `executemany` und Kill-Test: Backfill in 116 s veröffentlicht, Queue nach **3:32 min** leer, trotz 30 s DB-Ausfall.
- **Kill-Test:** Postgres wurde mitten im Backfill 30 s gestoppt.
  - Consumer: 5 Requeue-Ereignisse mit Backoff 1, 2, 4, … s.
  - Ergebnis: je Turbine 69.144 Zeilen, das entspricht exakt dem lückenlosen 10-s-Raster. Insgesamt 276.576 Zeilen, ebenso viele wie eingefügt.
  - DLQ: 5.565 Nachrichten, das entspricht exakt der Zahl der Malformed-Nachrichten. Alle haben einen der drei Malformed-Gründe (1.793 negativer Wind, 1.876 fehlender Timestamp, 1.896 unbekannte Turbine); keine gültige Nachricht ist in der DLQ.
- POST gegen den Stack: gültig → 202 und gespeichert; ungültig → 422 mit beiden Fehlern und in der DLQ.
- `scripts/check.sh` grün: Backend 149 Tests (93 %), Simulator 21 Tests.
  - Integrationstests gegen echtes RabbitMQ und Postgres, jeweils mit eigenen Queues pro Test: gültig, ungültig mit Grund in der DLQ, Nicht-JSON, Duplikat im selben und in einem späteren Batch, POST 202/422, Health/OpenAPI.
  - Unit-Tests: Batch-Klassifizierung sowie ack/nack/Backoff/DLQ-Verhalten mit Fakes.
- CI: RabbitMQ-Service-Container für das Backend, eigener Simulator-Job.

### M4 – erledigt
- **Pure Logik** (test-first, 100 % Coverage):
  - `app/preprocessing/filters.py`: `filter_reason()` mit Priorität storm > low_wind > fault > status; Windfilter unabhängig vom Status.
  - `app/preprocessing/aggregation.py`: `bin_start`, `group_by_bin`, `aggregate_bin` und `pending_range` (Event-Time-Watermark mit Gnadenfrist und Batch-Limit).
- **DB-Adapter:**
  - `app/repositories/telemetry.py`.
  - `app/tasks/aggregation.py`: ein Lauf pro Turbine in einer eigenen Transaktion, nicht überlappend per `pg_try_advisory_lock`. Das liegt bewusst in `tasks/`, damit `preprocessing/` rein bleibt.
- **Celery** (`app/tasks/celery_app.py`, `tasks.py`, `beat.py`):
  - Exchange `windmon.tasks` mit den Queues `windmon.aggregation`, `windmon.analysis` und `windmon.maintenance`, getrennt von den Telemetrie-Queues.
  - Kein Result-Backend; `task_acks_late`, `task_reject_on_worker_lost`, Prefetch 1.
  - Beat-Trigger verfallen nach 60 s und stauen sich bei ausgefallenem Worker nicht auf.
  - Beat nutzt einen `HeartbeatScheduler` (Datei-Heartbeat für den Healthcheck); der Worker-Healthcheck läuft über `celery inspect ping`. Genau eine Beat-Instanz (Kommentar in Compose).
  - Cleanup täglich um 03:00 UTC (`RAW_RETENTION_DAYS=14`).
- **Nachzügler (C2):** Die Ingestion zählt pro Batch, wie viele neu eingefügte Samples in einem schon aggregierten Bin liegen (`date_bin`-Join), und loggt eine Warnung mit Gesamtzähler.
- **Prüfung 1 und 2:**
  - `scripts/check.sh` grün: Backend 194 Tests, Simulator 21 Tests.
  - Unit-Tests: alle Fälle aus §10 plus exakt 70 % (42/60) gültig, 41/60 ungültig, leerer Bin, gemischte Gründe und Gleichstand, zu dünn vor dem Filtern, Rastergrenzen :00/:10/:20 inklusive 12:09:59.999999.
  - Integrationstests: Sturm-Bin (27 m/s, 0 kW) wird `is_valid=false`/`storm`, ein zweiter Lauf schreibt 0. Dazu Gnadenfrist, Batches mit „more pending“, Advisory-Lock blockiert parallele Läufe, Nachzügler wird gezählt und nicht neu aggregiert, Retention.
- **Prüfung 3** (Stack, frisches Volume, 8 Tage):
  - je Turbine **1.153 Bins**, lückenlos im 10-Min-Raster, 0 Duplikate
  - `sample_count` gültiger Bins im Mittel 59,7
  - **Anteil gültiger Bins: 89,0 %**; Rest `low_wind` 10,9 % und `insufficient_samples` 0,1 % (nur der jeweils erste Bin, weil der Backfill mitten im Bin startet)
  - `telemetry_data` füllt sich parallel zum Ingest, in Stufen im Beat-Takt (60 s). 0 Nachzügler.
- **Prüfung 4, Kill-Test:**
  - Worker 1: SIGKILL mitten im Backfill, Neustart nach 2 min. Dabei wurde die Selbst-Neuanstoßung ausgelöst („1.330 Bins, re-triggering“).
  - Worker 2: SIGKILL direkt nach den Batches von T1–T3, während T4 noch lief.
  - Ergebnis: je Turbine 1.152 Bins, lückenlos, 0 Duplikate.
- **Prüfung 5, Laufzeit:** **489 s (8:09 min)** vom `docker compose up` (Images vorgebaut) bis alle Bins aggregiert sind:
  - bis zum Simulator-Start: ~220 s (Containerstart und Healthcheck-Ketten unter Docker Desktop)
  - Ingest: ~265 s
  - Rest: Warten auf den nächsten Beat
  - Damit ist **§11 (≤ 5 Min) aktuell nicht erfüllt.** Hebel siehe unten, umgesetzt ist noch nichts (Absprache).

### Startzeit (zwischen M4 und M5) – erledigt
- **Hebel 1:** Healthchecks mit `start_interval` 1–2 s und längerer `start_period`. Der Simulator startet, sobald `ingestion` *gestartet* ist und nicht erst *healthy*; Topologie-Deklaration plus `mandatory`/persistent schützen vor Verlust.
- **Hebel 3:** `AGGREGATION_INTERVAL_S=10` (vorher 60).
- **Hebel 4:** Der Backfill-Start wird auf das 10-Min-Raster abgerundet (`SIM_BACKFILL_ALIGN_S=600`). Der erste Bin hat jetzt 60 Samples, 0 × `insufficient_samples`.
- **Hebel 2** (Ingest-Durchsatz): bewusst nicht umgesetzt.
- SPEC §11: „≤ 5 Minuten **ab Simulator-Start**“.
- **Messung** (frisches Volume, Images vorgebaut, 8 Tage):
  - Simulator läuft nach **74 s** (vorher ~220 s).
  - Alle Bins aggregiert nach **333 s** ab `up` (vorher 489 s), also **259 s = 4:19 min ab Simulator-Start**.
  - 1.153 Bins je Turbine, lückenlos.

### Fix nach Startzeit
- **RabbitMQ-Healthcheck-Race:** Mit `start_interval: 1s` lief `rabbitmq-diagnostics` (als root), bevor der Server sein Erlang-Cookie angelegt hatte. Das Cookie gehörte dann root, der Server stürzte mit `eacces` ab (Restart-Schleife, „dependency failed to start“). Reproduzierbar beim ersten M5-Start.
- Fix: Probe erst, wenn `/var/lib/rabbitmq/.erlang.cookie` existiert (Commit `a28aaf6`).
- Danach drei frische Starts ohne Neustart; der Simulator lief nach 21–35 s.

### M5 – erledigt
- **Pure Logik** (test-first, 36 Unit-Tests):
  - `app/analysis/power_curve.py`: `ReferenceCurve.expected_power` (0 unter Cut-in, Nennleistung über dem letzten Punkt) und `deviation_pct` (None unter 5 % Nennleistung).
  - `app/analysis/analyzer.py`: `severity_for`, `step()` als Zustandsmaschine (Fenster, Lückenregel, Öffnen/Fortschreiben/Schließen, Stale-Close nur in Event-Time) und `rebuild_window`.
  - Der Test `test_split_run_with_rebuilt_state_matches_continuous_run` prüft für jede Schnittstelle einer Serie: Ein geteilter Lauf mit aus der „DB“ rekonstruiertem Zustand liefert exakt dieselben Aktionen wie ein durchgehender Lauf.
- **Migration** `7c1e5a9d2b40`: `telemetry_data.analyzed_at` und ein partieller Index `(turbine_id, timestamp) WHERE analyzed_at IS NULL`.
- **Adapter** (`app/tasks/analysis.py`, `app/repositories/analysis.py`): ein Lauf pro Turbine in *einer* Transaktion.
  - Ablauf: `pg_advisory_xact_lock(hashtextextended('windmon.analysis.<id>'))` → Zustand aus der DB → alle `analyzed_at IS NULL` in Event-Time-Reihenfolge → `deviation_pct`, Events, `analyzed_at` → Commit.
  - Max. 1.000 Bins je Lauf, danach sofortiger Neu-Anstoß.
  - `diagnose_event` als Stub auf der Queue `windmon.analysis`.
- **Integrationstests (7):**
  - 20 % Unterleistung: genau 1 Event, `medium`, wird fortgeschrieben und bei Erholung geschlossen (`end_time` = Ende des letzten Bins).
  - `deviation_pct` nur für gültige und bewertbare Bins.
  - Zweiter Lauf ändert nichts.
  - Sechs Läufe zu je 3 Bins ergeben dasselbe wie ein Lauf.
  - Absturz mitten im Lauf: kompletter Rollback, danach korrekt.
  - Stale-Close nach 24 h Event-Time.
- `scripts/check.sh` grün: Backend 237 Tests, Simulator 24 Tests.
- **Prüfung 1, Falschalarm-Test** (Stack, 8 Tage, 4 gesunde Turbinen): **0 Events.**
  - 4.612 Bins, davon 4.101 gültig und 3.851 bewertbar; 250 gültige sind nicht bewertbar, weil P_soll < 5 %.
  - `deviation_pct` über alle bewertbaren Bins: Mittel −0,73 %, Standardabweichung 1,51 %, Min −18,7 %, Max +3,7 %, 99,9-Perzentil +3,3 %.
  - **Größtes Fenster-Mittel: +2,34 %** (Schwelle 12 %).
  - Systematik nach Windklasse, Ursache C1 (P_soll aus dem *mittleren* Wind, Jensen-Effekt): Im konvexen Bereich 4–8 m/s liegt die Ist-Leistung über dem Soll (Mittel −2,6 % bei 4 m/s, bis −18,7 %). Im konkaven Knick bei 9–12 m/s liegt sie leicht darunter (Mittel bis +0,7 %, Max +3,7 %).
  - Der steile Bereich um 4 m/s erzeugt also *Mehr*leistung, keine Fehlalarme. Die Beobachtung zu `MIN_EXPECTED_POWER_PCT` bleibt bestehen; eine Änderung ist nicht nötig.
- **Prüfung 2, Positiv-Test:** Integrationstest siehe oben. Im Stack wurde zusätzlich synthetische Unterleistung aufgeprägt (T2 −20 % über 6 h, T3 −30 % über 3 h). Ergebnis: genau 2 Events (T2 20,5 % `medium`, T3 30,1 % `medium`), beide nach Erholung geschlossen.
- **Prüfung 3, Kill-Test:** Eine Tabellensperre ließ die Analyse-Transaktionen von T2/T3 *mitten im Lauf* am Event-Insert warten (2 blockierte Transaktionen, 2.459 Bins offen). Dann SIGKILL auf den Worker, Sperre lösen, Neustart.
  - Ergebnis: Events und alle `deviation_pct` sind MD5-identisch zur Referenz ohne Kill.
  - 2 Events, keine Duplikate, kein offenes Event, 0 Bins ohne `analyzed_at`.
  - Ein erster Versuch per Log-Beobachtung kam zu spät, weil die Analyse aller 4.612 Bins weniger als 1 s dauert.
- **Prüfung 4, Idempotenz im Stack:** 8 zusätzliche `analyze_turbine`-Läufe; Events, Event-IDs, `deviation_pct` und `analyzed_at` sind unverändert (MD5).
- Hinweis: Die Stack-DB enthält seit dem Kill-Test die synthetisch veränderten T2/T3-Bins und 2 Events. Vor M6 also `docker compose down -v`.

### M6 – erledigt
- **Pure Regeln** (`app/diagnostics/`, test-first, 39 Unit-Tests):
  - `rules.py`: R1–R4, jede Regel eine eigene Funktion mit Status triggered / not_triggered / not_assessable.
  - Konfidenz-Formel: `0,4 + 0,4 × min(1, Überschreitung) + 0,2 × Anteil stützender Bins`, im Modul dokumentiert.
  - `engine.py`: Findings absteigend nach Konfidenz; der Fallback (0,2) kommt nur, wenn keine Regel auslöst.
  - `texts.py`: deutsche Sätze mit Dezimalkomma, Schwellen und Anzahl Messintervalle.
- **Adapter** `app/tasks/diagnosis.py`:
  - Eine Transaktion; dieselbe Turbinen-Sperre wie die Analyse (`lock_turbine`), also nie parallel zur Analyse derselben Turbine.
  - Diagnosefenster = letzte max(2, 3) gültige, analysierte Bins des Events. R4-Historie = bewertbare Bins der 7 Tage vor dem Fensterende; Historienlänge = erster Bin der Turbine bis Fensterende.
  - Ersetzt die DiagnosticLog-Zeilen nur, wenn sich das Ergebnis ändert; sonst ist der Lauf ein No-op.
- **Seed/Validierung:** Bei `SIM_TURBINE_COUNT > 4` erzeugen Seed (`extend_turbines`) und Simulator dieselben gesunden Kopien von T1 (T5 …, IDs `…-<n:012d>`); die Registry übernimmt sie beim Refresh.
- **Simulator** (`windsim/model.py`, alle Parameter in `.env`, deterministisch):
  - T2: Yaw +20° ab Tag 6, Leistung × cos³.
  - T3: Verschmutzung linear auf 15 % über 8 Tage, danach konstant.
  - T4: Pitch +8° ab Tag 7, Verlust 2,5 %/° → **20 %** (Demo-Annahme, bei jeder Windgeschwindigkeit). Gemessen: Event-Maximum 24,6 %, Live-Bins 19,9–20,8 %, also sicher über 12 %.
  - Sturm an Tag 5 ab Stunde 12 für 3 h mit 28 m/s.
  - Böen: 30 % × 180 s auf allen Turbinen, im Mittel 4 pro Tag, eigener Zufallsstrom.
- `scripts/check.sh` grün: Backend 282 Tests (`diagnostics` 93–100 %), Simulator 31 Tests.
- **Prüfung 5, Live-Betrieb** (16:25–16:41, zwei neue Live-Bins 16:20 und 16:30): T2-, T3- und T4-Events bleiben offen. Diagnosen nach jedem Bin neu geschrieben und stabil: T2 R1 1,00, T3 R4 1,00, T4 R2 0,84.
- **Prüfung 4, Kill-Test Diagnose:**
  - Ein erster Versuch traf nicht (die Sperr-Sitzung startete zu spät) und ist daher nicht gewertet.
  - Zweiter Versuch mit nachweislich gewährter Sperre auf `diagnostic_log`: 1 Diagnose-Transaktion hing am DELETE, die übrigen hinter der Turbinen-Sperre. Nach dem SIGKILL gab es 0 Zeilen.
  - Nach dem Neustart: MD5-identisch zur Referenz, 11 Zeilen, keine Duplikate.
  - Zwei weitere Diagnose-Runden: IDs und `created_at` unverändert (No-op).

### M6 – Stack-Lauf 1 (Defaults), Ergebnisse
- T1 0 Events; T2 1 Event, R1 Konfidenz 1,00; T4 1 Event, R2 Konfidenz 0,84 (21–24,6 %). Kein Event im Sturm (72 Sturm-Bins).
- **T3 flattert: 9 Events.** 8 kurze `low`-Events (12,1–13,9 %) an Tag 2–7 mit Fallback-Diagnose, dann R4 (Konfidenz 1,00) ab 11-02.
- Ursache überwiegend Böen (30 % × 3 min = bis 9 % im Bin) plus Verschmutzung; Rest-Flattern durch die Windverzerrung.
- **Offline-Messung** (gleiche pure Funktionen, Baseline reproduziert den Stack exakt). Events bei T3:
  - Baseline: 9
  - A: Endverlust 20 %: 9
  - B: Fenster 3: 4
  - C: A + B: 4
  - ohne Böen: 2
  - D: Böen 15 %: 2
  - E: D + Fenster 3: 2
  - F: Fenster 4: 2
  - G: Böen 15 % + Endverlust 20 %: 5
  - **H: Fenster 3 + Böen 15 % + Endverlust 20 %: 1** (ab 10-31 08:00)
  - T1, T2 und T4 sind in allen Varianten unverändert (0, 1, 1). **Entscheidung beim Nutzer.**
- Böen-Robustheit T1: größtes Fenster-Mittel mit Böe 9,23 % (ohne Böe 5,13 %), Abstand zur Schwelle 2,77 Prozentpunkte.
- Laufzeit: ab Simulator-Start 8:23 min, bis alles analysiert ist. Davon Ingest ~5:07 min (~920 Nachrichten/s), danach hängen Aggregation und Analyse ~3 min hinterher. **§11 ist damit nicht erfüllt.** Mögliche Hebel (nicht umgesetzt): eigener Worker für `windmon.analysis`, höhere Worker-Concurrency, Hebel 2 (zweite Ingestion-Instanz); vorher Messung auf ruhiger VM, wegen des Startstillstands.
- Beobachtung beim Start: Alle Python-Container standen nach einem großen Image-Build ~6,5 min vor ihrer ersten Logzeile, Postgres und RabbitMQ liefen bereits. Vermutlich Ressourcenengpass in der Docker-VM (4 CPUs, 3,8 GB); noch nicht reproduziert.

### M6b Thema 1 – T3-Flattern (Böen 15 %, Messungen, Entscheidung offen)
- **Umgesetzt:** `SIM_GUST_DROP_PCT` Default **15** (Akzeptanzfall §5.2).
- **Neue Tests:**
  - 30-%-Stresstest im Simulator und im Analyzer (gesunde Turbine, Worst Case mit +3,7 % Knick-Bias: kein Event; im Stack gemessen 9,23 %, Abstand 2,77 Prozentpunkte).
  - Hysterese: Pendeln 9 ↔ 13 % bleibt ein Event; zwei Bins bei 9 % schließen es.
  - Die bestehenden Lebenszyklus-Tests bleiben grün.
- `CLOSE_THRESHOLD_PCT` bleibt **10**: Kein anderer Wert erreicht das Ziel robust (siehe unten).
- **Offline-Messung**, immer Böen 15 %, Endverlust 15 %, pure Funktionen. Die Baseline (Böe 30 %, close 10) reproduziert den M6-Stack: T3 = 9.

  Ursprüngliche Startzeit (10-26 16:10):

  | Variante | T1 | T2 | T3 | T4 | Erkennung T2 / T4 |
  |---|---|---|---|---|---|
  | Fenster 2, close 10 | 0 | 1 | 2 | 1 | 20 / 20 min |
  | Fenster 2, close 9 | 0 | 1 | 2 | 1 | 20 / 20 min |
  | Fenster 2, close 8 | 0 | 1 | 1 | 1 | 20 / 20 min |

  Robustheit über 6 Startzeiten (+0/4/8/12/16/20 h), T3-Events je Start:

  | Variante | T3 | Sonstiges |
  |---|---|---|
  | Fenster 2, close 9 / 8 / 7 | 2–4 / 1–4 / 1–4 | T2 bei +12 h 2 Events (close 9 und 8) |
  | Fenster 3, close 10 / 9 / 8 | 1–4 / 1–3 / 1–3 | Erkennung T2 30 statt 20 min (+10 min), T4 20 min |
  | `MIN_EXPECTED_POWER_PCT=10`, close 10 / 8 | 2–6 / 1–3 | T2-Erkennung teils 40 min |
  | Endverlust 20 %, close 10 / 8 | 3–9 / 2–3 | T2 teils 2 Events |
  | **Zusammenführung 24 h, close 10, Fenster 2** | **1 bei allen 6** | T1 0, T2 1, T4 1 bei allen 6; Latenz unverändert |
  | Zusammenführung 12 h | 1–2 | |

- **Ursache:** T3 wandert mit ~1,9 %/Tag durch die Schwelle und endet nur 3 Prozentpunkte darüber. Windabhängige Verzerrung und Rauschen schieben das Fenster-Mittel immer wieder unter jede Schließschwelle. Das ist ein Problem des Lebenszyklus, kein Parameterproblem.
- **Vorschlag (nicht umgesetzt, neue Regel → Entscheidung Nutzer):** `EVENT_MERGE_GAP_HOURS=24`. Öffnet innerhalb von 24 h Event-Time nach dem Schließen ein neues Event derselben Turbine, wird stattdessen das vorige Event wieder geöffnet und fortgeschrieben. Kleinste wirksame Änderung: betrifft nur das Schließen/Wiederöffnen, nicht Erkennung oder Schwellen; 24 h passt zu `EVENT_STALE_CLOSE_HOURS`.

### M6b Thema 2 – Laufzeit (gemessen, kein Code-Fix nötig)
- **Docker-VM:** 4 CPUs, 3,8 GB RAM (Docker Desktop, WSL2).
- **Messlauf „vorher“** (frisches Volume, vorhandene Images, Böen 30 %), Zeiten ab Simulator-Start:
  - Ingest-Ende, Aggregations-Ende und Analyse-Ende jeweils **299 s (4:59 min)**. Aggregation und Analyse halten mit dem Ingest Schritt.
  - Simulator lief 191 s nach `up`; Backfill-Publish 195,9 s.
- **Hypothese „Diagnose ist der Engpass“ widerlegt:** `diagnose_event` 31 Aufrufe, zusammen 1,0 s (max. 0,13 s). Diagnose läuft einmal pro Analyse-Lauf und Event, nicht pro Bin. `analyze_turbine` 104 Aufrufe, 5,5 s. `aggregate_closed_bins` 29 Aufrufe, 51 s (größter Lauf 20,6 s beim ersten Nachholen). Der vorgeschlagene Fix ist nicht nötig und **nicht umgesetzt**.
- **Messlauf „nachher“** (Böen 15 %, sonst identischer Code):
  - alle drei Enden bei **185 s (3:05 min)**
  - Simulator nach 67 s, Backfill-Publish 104,6 s
  - Diagnose 19 Aufrufe in 0,4 s
- **Bewertung:** Die Laufzeit schwankt mit dem Zustand der Docker-VM: 185–299 s in diesem Schritt, 503 s in M6. Bei gleichem Code liegt der Unterschied im Ingest-Durchsatz und im Container-Start. **§11 (≤ 5 min ab Simulator-Start) ist in beiden sauberen Läufen erfüllt, im M6-Lauf nicht.** §11 nicht geändert.
- **Optionen, falls robuste Reserve gewünscht** (Entscheidung Nutzer):
  1. Hebel 2: zweite Ingestion-Instanz (`scale: 2`, Inserts idempotent).
  2. Docker-VM vergrößern (z. B. 6 CPUs, 6 GB) und als Voraussetzung im README nennen.
  3. Backfill-Dauer für die Demo verkürzen. Geht nicht ohne Weiteres, weil R4 7 Tage Historie braucht.
- **Wiederholte Prüfungen nach M6b** (Stack „nachher“):
  - Falschalarm: T1 0 Events.
  - Kill-Test Diagnose: Sperre nachweislich gewährt, 1 Transaktion mitten im DELETE blockiert, nach dem Kill 0 Zeilen, nach dem Neustart MD5-identisch, keine Duplikate; zweite Runde ohne Änderung.
  - Live 5 min: ein neuer Bin analysiert, T2/T3/T4 offen und Diagnosen stabil.
  - Events: T2 1 (R1 1,00), T3 3 (2 × Fallback, dann R4 1,00), T4 1 (R2 0,84). T3 flattert erwartungsgemäß weiter, siehe Thema 1.

### M6c – Event-Zusammenführung – erledigt
- **Regel** (SPEC §3/§5.2): `EVENT_MERGE_GAP_HOURS=24`, gemessen in Event-Time. Würde ein neues Event öffnen und endete das letzte geschlossene Event der Turbine höchstens 24 h vor dem Beginn des auslösenden Fensters, wird das alte Event wieder geöffnet: `start_time` bleibt, das Maximum bleibt, die Severity steigt nur, `reopen_count + 1`, danach Diagnose.
- **Stale geschlossene Events** werden nie wieder geöffnet. Dafür gibt es eine explizite Spalte `closed_stale`, weil die Lücke am Rand nur 23 h 50 min betragen kann (der auslösende Bin ist selbst 10 min lang). Das ist durch einen Test belegt.
- **Pure** `step()`: neuer Zustand `last_closed` und neue Aktion `EventReopened`. Der Adapter rekonstruiert `last_closed` aus dem zuletzt geschlossenen Event der Turbine.
- **Migration** `9d2f4b7e1a63`: `reopen_count` und `closed_stale`.
- **Tests:**
  - Flattern innerhalb des Abstands ergibt 1 Event mit Wiederöffnungen.
  - 24 h + 10 min Abstand ergibt ein neues Event, genau 24 h noch Zusammenführung.
  - 30 h Abstand ergibt 2 Events.
  - Ein stale geschlossenes Event wird nicht wieder geöffnet.
  - Maximum und Severity sinken nie.
  - Restart-Äquivalenz an jeder Teilungsstelle, jetzt auch mit Wiederöffnen.
  - In der DB: `reopen_count` und Diagnose-Auslösung.
  - Backend 294 Tests, Simulator 33 Tests, alle grün.
- **Offline über 6 Startzeiten** (Fenster 2, close 10, Böen 15 %): bei **allen** Starts T1 0, T2 1, T3 1, T4 1. Erkennung T2/T4 bei allen 20 min. `reopen_count` T3 1–5, T2 0–1.
- **Frischer Stack:**
  - T1 0; T2 1 (R1 1,00); T3 1 (`reopen_count` 4, R4 1,00); T4 1 (R2 0,84).
  - Fertig 264 s ab Simulator-Start. Der Simulator lief nach dem Image-Build erst nach 218 s.
  - Live 5 min stabil, ein neuer Bin analysiert.
- **Kill-Test Analyse:** Sperre auf `underperformance_event` nachweislich gewährt, 2 Transaktionen mitten im Lauf blockiert, nach dem Kill 0 Events. Danach Neu-Analyse aller Bins: Events und `deviation_pct` MD5-identisch zur Referenz (inkl. `reopen_count`).
- README angelegt mit Laufzeit-Hinweis (Richtwert, empfohlen 4 CPUs / 6 GB); die vollständige README folgt in M8.

### M7 – erledigt
- **Lese-API** (`app/api/turbines.py`, `events.py`, `pipeline.py`, Modelle in `app/schemas/api.py`, Queries in `app/repositories/read.py`):
  - Endpunkte laut §6, Pagination mit Obergrenze, ISO-8601 mit Zeitzone, 404/422.
  - Ampel und Backfill-Erkennung pure in `app/api/status.py`.
  - Pipeline-Status per Management-API (httpx), Teilergebnis ohne Broker.
- **Dashboard** (`dashboard/`, Paket `windmon_dashboard`, Streamlit 1.66, Plotly), Zugriff nur über `api_client.py`:
  - 4 Seiten mit `st.navigation`, Aktualisierung per `st.fragment(run_every)`, `st.cache_data(ttl)`.
  - Klartext-Erklärungen und empfohlene Prüfung je Ursache für Servicetechniker.
  - Hinweis „Event wurde N× kurz unterbrochen“ bei `reopen_count`.
  - pandas/pyarrow werden im Einstiegsskript vorgeladen. Der erste Aufruf der Events-Seite hing sonst > 10 s beim Laden für `st.dataframe`.
- **Gateway** (`gateway/nginx.conf`): `/` → dashboard inkl. WebSocket (Upgrade-Header, `proxy_read_timeout 86400s`, `proxy_buffering off`), `/api/` unverändert → backend, `/healthz`.
- **Compose:**
  - Nach außen nur 8080 (Gateway), 8501 (Dashboard), 15672 (RabbitMQ-UI). Postgres, AMQP und Backend nur intern.
  - Das Dashboard bekommt **kein** `env_file`, nur seine eigenen Variablen. Vorher waren `POSTGRES_*` im Container sichtbar; behoben.
  - Healthchecks mit `start_period: 300s`. Grund: Nach einem großen Image-Build standen die Python-Container ~2 min vor der ersten Logzeile, die Checks wurden mit 60 s *unhealthy* und Compose brach Dashboard/Gateway ab. Dank `start_interval` 1–2 s kostet das keine Zeit; danach war alles nach 13 s bzw. 30 s healthy.
- **Performance-Fix:** `latest_received_at` kam aus `max(received_at)` mit Seq-Scan über `raw_telemetry`; jetzt `received_at` des neuesten Samples über den Unique-Index. `/turbines` sank von 0,2–1,7 s auf 10 ms (p50).
- **Tests:**
  - Backend 320 (+26 API: jeder Endpunkt, Filter, Pagination, leere Ergebnisse, 404/422, Pipeline mit und ohne Management-API; dazu 7 Ampel-/Backfill-Unit-Tests).
  - Dashboard 21 (api_client mit MockTransport, jede Seite per AppTest mit Daten, leer und bei API-Fehler).
  - Simulator 33. CI-Job für das Dashboard ergänzt.
- **Prüfschritte im frischen Stack:**
  1. curl über :8080 gegen health, docs, turbines (T1 grün, T2/T3 gelb, T4 rot), events (3 Events, T3 `reopen_count` 4), events/{id} (R4 1,00 mit Text), pipeline/status (raw 0, DLQ 5568). 404 und 422 greifen.
  2. WebSocket über das Gateway: `HTTP/1.1 101 Switching Protocols`. Alle 4 Seiten im eingebauten Browser ohne Fehlermeldung gerendert; Power Curve per Screenshot geprüft (Kurve, Band, gültig blau, gefiltert grau).
  3. grep: keine sqlalchemy/psycopg/asyncpg/POSTGRES/DATABASE_URL im Dashboard-Code; keine DB-/Broker-Variable im Container; keine DB-Pakete installiert.
  4. Backend 30 s gestoppt: Übersicht zeigt „Daten derzeit nicht verfügbar … ConnectError“ und erholt sich nach dem Neustart ohne Neuladen.
  5. Antwortzeiten (20 Aufrufe, voller Datenbestand): power-curve (1.153 Bins, 235 KB) p50 29 ms / p95 47 ms; events p50 13 ms / p95 28 ms; turbines p50 10 ms / p95 22 ms.
  6. Frischer Stack ohne Daten bzw. mitten im Backfill: Alle 4 Seiten rendern (Backfill-Hinweis, graue Ampeln, „Keine Events“, Teil-Power-Curve); kein Absturz.

### M7b – Next.js-Dashboard – in Arbeit (Übergabe)

Branch `feature/nextjs-dashboard`. Der Commit „WIP“ ist ein **Zwischenstand**: Er wurde gepusht, um auf einem anderen Rechner weiterzuarbeiten. Auf dem alten Rechner war kein Platz mehr (C: voll, Docker-Absturz, beschädigter Build-Cache).

**Ausgangslage:**
- Basis ist M7. Das im Auftrag erwähnte M8 mit Tag `streamlit-mvp` gab es nicht. Der Nutzer entschied „M7 als Basis nehmen“; es wurde **kein Tag** gesetzt.
- `smoke_test.sh`, `check_env.py`, `DEMO.md`, `ARCHITEKTUR.md` und `TRACEABILITY.md` sind direkt für Next.js entstanden.
- Backend, Simulator und API sind **unverändert**. API-Änderungen (Felder, CORS, Endpunkte) und Backend-Fixes nur nach Rücksprache.

**Fertig (geschrieben, teilweise geprüft):**
- **Dashboard** `dashboard/`:
  - Next.js 16.4.5, React 19.3.1, TypeScript 5.9 strict, SWR 2.5.1, ECharts 6.1 (modular, dynamischer Import), lucide-react, Inter.
  - Vier Seiten `/`, `/power-curve`, `/events` mit `/events/[id]`, `/pipeline`, dazu Healthcheck `/healthz`.
  - API-Typen aus `openapi/openapi.json` per openapi-typescript (`npm run gen:api`, Prüfung mit `check:api`).
- **Einstellungen zur Laufzeit:** Das Root-Layout (`force-dynamic`) liest `DASHBOARD_REFRESH_S`, `DASHBOARD_API_TIMEOUT_S`, `DEVIATION_THRESHOLD_PCT`, `SEVERITY_MEDIUM_PCT` und `SEVERITY_HIGH_PCT` pro Anfrage. Der Nachweis ist `scripts/test_runtime_config.sh`.
- **Compose:**
  - `dashboard` ist ein Standalone-Build (non-root, intern :3000, kein `env_file`). Port 8501 ist entfernt.
  - Im Profil `dev`: `web-tests` (Lint, tsc, API-Typen, Vitest) und `web-e2e` (Playwright-Image).
- **Gateway:**
  - `/` geht zum Dashboard, `/api/` unverändert zum Backend.
  - `/_next/static` ist immutable gecacht, HTML und API haben `no-store`.
  - Docker-DNS-Resolver, damit neu gestartete Container erreichbar bleiben. Die WebSocket-Konfiguration ist entfernt.
- **CI:** Node-Job (Cache, Lint, Typecheck, `check:api`, Vitest, Build, Playwright gemockt) und Schema-Diff im Backend-Job.
- **Skripte:** `check.sh` (inkl. `check_env.py` und Dashboard), `smoke_test.sh [--fresh]`, `fresh_clone_test.sh`, `export_openapi.py`.
- **Doku:** README, DEMO.md, ARCHITEKTUR.md (Begründung des Wechsels), TRACEABILITY.md, SPEC §2/§8/§12, CLAUDE.md.
- **Zuletzt grün:** Vitest (32 Tests), `tsc --noEmit`, ESLint. Screenshots der Übersicht wurden gezeigt; vom Nutzer kamen noch keine Design-Korrekturen.

**Offen (in dieser Reihenfolge):**
1. Gemockte Playwright-Tests: `docker compose --profile dev run --rm --build web-e2e npx playwright test --project=mocked`. Sie liefen noch nie bis zum Ende durch; Fehler sind zu beheben.
2. `bash scripts/check.sh` muss grün sein. Backend und Simulator sind unverändert und müssen grün bleiben.
3. Frischer Stack (`docker compose down -v`, dann `up -d --build --wait`) mit vollem Backfill, danach:
   1. Alle 4 Seiten über :8080, Screenshots Desktop und 360 px, keine Konsolenfehler.
   2. Backend 30 s stoppen: Fehler erscheint, Selbstheilung ohne Neuladen.
   3. Dashboard-Container neu starten, zuerst die Events-Seite öffnen, Kaltstart bis zur Anzeige messen.
   4. grep-Nachweis in Code und laufendem Container: keine DB-Pakete, keine DB-Variablen.
   5. Lighthouse (Performance, Accessibility) für Übersicht und Power Curve.
   6. Antwortzeiten der Seiten mit vollem Datenbestand und Bundle-Größe je Seite.
   7. `scripts/test_runtime_config.sh`, `scripts/smoke_test.sh` und `scripts/fresh_clone_test.sh` grün.
4. Messwerte hier eintragen.
5. Commit, Push, CI-Ergebnis mit Screenshots an den Nutzer, dann **auf sein Merge-Okay warten**. Nicht selbst mergen.

**Befund DLQ (nur Bericht, Backend nicht geändert):**
- Die 5.576 Nachrichten in `telemetry.dlq` entsprechen genau `published malformed=5576` des Simulators. Alle stammen von `ingestion`: 1.901 unbekannte Turbine, 1.879 fehlender Timestamp, 1.796 Wind außerhalb des Bereichs. Keine gültige Nachricht ist darunter.
- Das ist beabsichtigt (`SIM_MALFORMED_RATE=0.02`, zusätzliche Nachrichten).
- Die DLQ hat weder Consumer noch TTL und wächst im Live-Betrieb um etwa 690 Nachrichten pro Tag.
- Vorschlag, umzusetzen erst nach Freigabe: `x-message-ttl` oder `x-max-length` auf der DLQ, oder die Rate senken bzw. nur für die Demo aktivieren.

**Mögliche nächste Schritte (die API liefert dafür heute keine Daten):**
- Turbinen-Koordinaten für einen echten Lageplan
- Leistung in MW, Ertrag, Wetterdaten
- Eigener Status für Simulator und Analyse in `pipeline/status`
- Schwellen über die API statt über die Dashboard-Umgebung
- Kurzursache direkt in der Event-Liste; das Dashboard lädt sie heute einzeln über `events/{id}`

### M9 – Turbinen zur Laufzeit anlegen – umgesetzt (Branch `feature/turbine-management`)

**Umfang (SPEC §3, §6, §7, §8 Seite 5, §12, §13):**
- **Backend:** `POST /api/v1/turbines` (201, 409 bei vergebenem Namen, 422 bei ungültigen Daten) und `GET /api/v1/turbines/{id}` mit Stammdaten und Kennlinie. Gleiche Prüfregeln wie der Seed (`check_curve_shape`, `check_curve_ends_at_rated` in `app/seed/parsing.py`), Pydantic-Modell `app/schemas/turbines.py`, Schreiben in einer Transaktion (`app/repositories/turbines.py`). Ein gemeinsames `CurvePoint`-Modell für Seed, Referenzkurve und API.
- **Simulator:** `windsim/catalog.py` fragt alle `SIM_TURBINE_REFRESH_S` die API ab. Beim ersten erfolgreichen Abruf übernimmt er alle vorhandenen Nicht-Seed-Turbinen, später neue erst beim zweiten Sehen (Ingestion-Registry kennt sie dann). Übernommene Turbinen sind gesund (`scenarios=False`), Seed-IDs werden nie aus der API übernommen.
- **Dashboard:** Seite `/turbines` (Navigation „Turbinen“) mit Tabelle und Formular; Kennlinie als CSV, vorbelegt aus einer wählbaren Vorlage; deutsche Prüfmeldungen vor dem Senden, 409/422 der API am Formular.
- **Neue Variablen:** `SIM_API_URL`, `SIM_API_TIMEOUT_S`, `SIM_TURBINE_REFRESH_S` (in `.env.example` dokumentiert).

**Geprüft:**
- `scripts/check.sh` grün: Backend 348 Tests (92 %), Simulator 42, Dashboard 45 Vitest, OpenAPI und API-Typen aktuell.
- Stack: Turbine „Nord-1“ im Dashboard angelegt (10:30 UTC). Ingestion-Registry kannte sie ab 10:31:01, Simulator übernahm sie 10:32:00 (zweiter Abruf). Messwerte in `raw_telemetry`, keine DLQ-Meldung für ihre ID.
- Beim Stack-Neustart war das Backend beim ersten Simulator-Abruf noch nicht bereit; der Simulator lief mit den Seed-Turbinen weiter und holte den Abruf im nächsten Intervall nach.

**Offen:**
- Bins und Analyse für „Nord-1“ im Stack noch nicht angesehen (Live-Daten erst nach dem Backfill des Simulator-Neustarts).
- Gemockte Playwright-Tests für `/turbines` fehlen noch (Vitest deckt Formular, Fehler und Erfolg ab).
- Bekannt: Eine per API angelegte Turbine namens „T5“ würde später den Seed-Eintrag T5 (`SIM_TURBINE_COUNT=5`) blockieren (Name unique).

### M10 – Weitere SCADA-Größen, Tabs „Messwerte“ und „Park-Vergleich“ – umgesetzt (Branch `feature/turbine-management`)

**Umfang (SPEC §3, §4, §5.1, §6, §7, §8 Seiten 6–7, §12):**
- **Neue optionale Messgrößen:** Windrichtung (0…<360°), Rotordrehzahl (0…`VALIDATION_ROTOR_SPEED_MAX_RPM`) und Außentemperatur (`VALIDATION_AMBIENT_TEMP_MIN_C`…`MAX_C`). Sie werden in Nachricht, Validator, `raw_telemetry` und `telemetry_data` geführt (Migration `4b8e2f1c6a90`). Alte Nachrichten ohne diese Felder bleiben gültig. Die Windrichtung wird im Bin als Kreismittel aggregiert, die anderen Größen als arithmetisches Mittel.
- **Simulator:** Windrichtung als OU-Prozess um `SIM_WIND_DIRECTION_MEAN_DEG`, mit kleiner Streuung je Turbine. Rotordrehzahl folgt dem Wind und ist 0 bei `STOPPED`. Außentemperatur mit Tagesgang. Eigener Zufallsstrom (`sim_seed + 3`): Wind, Leistung und Szenarien sind bitgleich zu vorher (Test).
- **API:** `GET /api/v1/park/daily?from&to` liefert Tageswerte je Turbine und UTC-Tag: Bins, Betriebs-Bins, Verfügbarkeit, Energie, Soll- und Ist-Energie der gültigen Bins, Verlust und mittlere Abweichung. Default ist `PARK_DAILY_DEFAULT_DAYS`, maximal `PARK_DAILY_MAX_DAYS`, sonst 422. Die Logik ist rein in `app/analysis/park.py`.
- **Dashboard:**
  - `/measurements` („Messwerte“): Turbine und Zeitraum stehen in der URL. Sieben gestapelte Zeitreihen-Panels mit gemeinsamem Zoom und Fadenkreuz, eine Achse je Panel. Gefilterte Bins sind grau, die Abweichung hat eine Schwellenlinie. Dazu eine Windrose (12 Sektoren × 5 Windklassen, mit Tabelle) und eine Kennwert-Tabelle (Min/Mittel/Max).
  - `/park` („Park-Vergleich“): KPIs, Ist- gegen Soll-Energie je Turbine, Verfügbarkeit, eine Heatmap der mittleren Abweichung je Turbine × Tag (divergierend ±20 %, mit Tabelle), tägliche Energie je Turbine und eine Vergleichstabelle.
  - Paletten (kategorial, sequenziell, divergierend) sind je Theme mit dem Dataviz-Validator geprüft (`chartColors` in `theme.tsx`).

**Geprüft:**
- `scripts/check.sh` grün: Backend 377 Tests, Simulator 47, Dashboard 59 Vitest.
- Stack: Migration lief und alle Dienste sind healthy. `/park/daily` (8 Tage, 5 Turbinen) antwortet in ~1,5 s. Die Heatmap zeigt die Szenarien: T3 steigt von 1,6 % auf 15 %, T4 liegt ab dem 6./7. Tag bei 13–20 %, T1 und Nord-1 um 0 %.
- Beide Tabs rendern ohne Konsolenfehler, auch in schmaler Ansicht.

**Hinweis / offen:**
- Bins, die vor M10 geschlossen wurden, bleiben ohne die neuen Felder: Der Simulator-Neustart liefert die Rohdaten zwar erneut, abgeschlossene Bins werden aber nicht neu aggregiert. Windrose und Rotordrehzahl füllen sich daher erst mit neuen Bins. Für eine volle 8-Tage-Historie: `bash scripts/smoke_test.sh --fresh` oder `docker compose down -v` (löscht auch per API angelegte Turbinen).
- Gemockte Playwright-Tests für die beiden neuen Tabs fehlen noch (Vitest deckt Hilfsfunktionen und Views ab).

### M11 – Anlagen-Cockpit je Turbine – umgesetzt (Branch `feature/turbine-management`)

**Umfang (SPEC §3, §4, §6, §7, §8 Seite 8, §12):**
- **Neue Messgrößen:** `main_bearing_temp_c`, `gearbox_oil_temp_c` (optional; Prüfbereich wie Generatortemperatur). Sie laufen durch Validator, Rohdaten, Bins (Mittelwert) und Telemetrie-API. Migration `7c3a9e5d2b14`.
- **Simulator:** je Seed-Turbine eine geplante Wartung (Tag 2 + Index, 8–12 Uhr UTC, `MAINTENANCE`) und zufällige Störungen (0,3 pro Tag, 30–120 min, `FAULT`), beide mit 0 kW. Hauptlager- und Getriebeöltemperatur folgen der Last träge. Szenario T1: das Getriebeöl erwärmt sich über 8 Tage um bis zu 12 °C, ohne Leistungsverlust. Eigene Zufallsströme (`seed + 4`, `+ 5`): Wind und Szenarien sind unverändert (Test).
- **API:** `GET /api/v1/turbines/{id}/insights` (pure `app/analysis/insights.py`). Liefert:
  - letzten Bin und Energie
  - IEC-61400-26-Zeitkategorien und Verfügbarkeit
  - Energieverluste je Ursache (Pareto)
  - Tageswerte (Temperaturen Mittel/Max, Unterleistungs-Stunden)
  - Heatmap Stunde × Tag
  - Komponentenzustand: Diagnose des offenen Events → `critical`, Temperatur über der Warngrenze in den letzten 24 h → `warning`
- **Neue Variablen:** `INSIGHTS_DEFAULT_DAYS`, `INSIGHTS_MAX_DAYS`, `TEMP_WARN_MAIN_BEARING_C` (60), `TEMP_WARN_GEARBOX_OIL_C` (70) sowie die `SIM_MAINTENANCE_*`, `SIM_FAULT*`, `SIM_*_TEMP_*` und `SIM_T1_GEARBOX_*`-Parameter.
- **Dashboard:** Tab „Anlagen-Cockpit“ (`/cockpit`) mit Turbine und Zeitraum in der URL. Kacheln:
  - Leistungs-Tacho mit Wind, Drehzahl, Status und Energie
  - Temperatur-Balken mit Warngrenzen
  - Gondel-Schema mit Komponentenzustand (Farbe + Symbol + Text)
  - Unterleistung pro Tag
  - Verlust-Pareto
  - IEC-Ring mit Verfügbarkeit
  - Temperaturverläufe mit Grenzlinien
  - Unterleistungs-Heatmap
  - Tabellen für die Werte

**Geprüft:**
- `scripts/check.sh` grün: Backend 406 Tests, Simulator 52, Dashboard 65.
- Stack: Migration lief, alle Dienste healthy. `/turbines/{id}/insights` antwortet mit 200 (8 Tage in ~4 s). Das Cockpit rendert alle Kacheln ohne Konsolenfehler.

**Hinweis / offen:**
- Bestehende Bins haben keine Komponenten-Temperaturen, und in der vorhandenen Historie gibt es keine Wartungen oder Störungen. Bei einem Neustart des Simulators wird die Vergangenheit nicht neu aggregiert. Eine volle Historie gibt es nur mit einem frischen Stack (`bash scripts/smoke_test.sh --fresh` bzw. `docker compose down -v`); das löscht auch per API angelegte Turbinen.
- Beobachtung: Das offene Event von T4 (Pitch-Szenario) wird zurzeit mit „Verschmutzung“ (R4, Konfidenz 1,0) statt „Pitch-Fehlstellung“ diagnostiziert. Das Cockpit zeigt deshalb die Rotorblätter als Befund. Ursache noch nicht untersucht; möglicherweise eine Folge der 9-Stunden-Lücke durch den Docker-Ausfall.
- `/insights` braucht für 8 Tage ~4 s. Falls das stört: Index oder Vorberechnung prüfen.

### M12 – Interaktive Parkkarte mit Koordinaten – umgesetzt (Branch `feature/turbine-management`)

**Umfang (SPEC §3, §6, §8 Seite 1, §12):**
- **Datenmodell:** `turbine.latitude` / `turbine.longitude` (WGS84-Grad, optional, nur als Paar; CHECK-Constraints für Vollständigkeit und Wertebereich). Migration `2e6f8a1c4d37`.
- **Seed:** T1–T4 bekommen **erfundene** Demo-Koordinaten auf Ackerflächen im Friedrichskoog (Dithmarschen) (Reihe, ca. 450 m Abstand). Weitere Seed-Turbinen setzen die Reihe nach Osten fort. Der Loader füllt nur fehlende Koordinaten; per API gesetzte Werte bleiben erhalten.
- **API:** `POST /turbines` nimmt optional `latitude`/`longitude` an (beide oder keine). `GET /turbines` und `GET /turbines/{id}` liefern sie mit.
- **Dashboard:**
  - Die Übersicht zeigt statt des schematischen Lageplans eine Leaflet-Karte. Satellit (Esri World Imagery) ist voreingestellt, „Karte“ (OpenStreetMap) und die Ortsnamen-Ebene lassen sich umschalten.
  - Zoom per Mausrad und Buttons; Maßstab.
  - Marker zeigen Name, Ampelfarbe und Statustext. Ein Klick öffnet die Details, das Popup verlinkt Cockpit und Messwerte.
  - „Alle Turbinen“ zoomt auf den ganzen Park.
  - Unter der Karte bleibt die Turbinenliste (Tastatur, Screenreader). Turbinen ohne Koordinaten werden dort genannt.
  - Das Formular „Turbine hinzufügen“ hat die optionalen Felder Breite und Länge.
- Die Kacheln lädt der Browser direkt von Esri bzw. OSM; ohne Internet bleibt die Karte grau, die Liste funktioniert weiter.

**Geprüft:**
- `scripts/check.sh` grün: Backend 425 Tests, Simulator 52, Dashboard 73.
- Stack: Migration `2e6f8a1c4d37` lief, alle Dienste healthy, `GET /turbines` liefert die Koordinaten.
- Im Browser:
  - Satellitenbild lädt und Zoom funktioniert.
  - Die Marker liegen auf Ackerflächen. Die erste Wahl lag im Watt der Meldorfer Bucht und wurde korrigiert.
  - Klick auf einen Marker wählt die Turbine (URL, Details mit Koordinaten) und öffnet das Popup.
  - Umschalten auf „Karte“ lädt die OSM-Kacheln.
  - Nord-1 (ohne Koordinaten) steht unter der Karte.
  - Keine Konsolenfehler.

**Hinweis / offen:**
- Der Seed füllt nur fehlende Koordinaten. Ein Stack mit den ersten Testwerten (Watt) behält sie; im laufenden Dev-Stack wurden sie per SQL auf die neuen Seed-Werte gesetzt.
- Das Mausrad zoomt die Karte, sobald der Zeiger darüber steht. Beim Scrollen der Seite kann das stören; Alternative wäre Zoom erst nach Klick in die Karte.
- Gemockte Playwright-Tests für Marker und Popup fehlen (die Vitest-Tests ersetzen die Karte durch einen Stub).

### M12b – Position bearbeiten, Power Curve und Design-Überarbeitung – umgesetzt (Branch `feature/turbine-management`)

**Anlass:** Nord-1 fehlte auf der Karte, weil sie vor M12 per API ohne Koordinaten angelegt wurde und sich die Position nachträglich nicht setzen ließ. Außerdem wirkten die Power Curve und das Gesamtbild unruhig.

**Umfang:**
- **API:** `PUT /api/v1/turbines/{id}/position` setzt oder entfernt die Kartenposition (beide Werte oder beide `null`; 404/422). Nord-1 steht jetzt östlich von T4 (54,0250° N, 8,8876° O).
- **Turbinen-Seite:** Spalte „Position“ mit „Position setzen“ / „Ändern“; Inline-Editor mit Prüfung wie beim Anlegen und „Position entfernen“. Die Übersicht verlinkt bei Turbinen ohne Koordinaten dorthin.
- **Power Curve:**
  - Soll-Kennlinie in neutraler Farbe; gestrichelte Toleranzgrenze (−12 %) statt eines symmetrischen ±-Bands über der Nennleistung.
  - Punkte unter der Toleranz rot, gefilterte als graue Ringe.
  - Legende mit Anzahl je Gruppe; Kennzahlen-Panel (Anteil bewertet, Anteil unter Toleranz, mittlere Abweichung, Filtergründe als Balken).
  - Achsen begrenzt auf Nennleistung + 10 % und mindestens 25 m/s.
- **Design (alle Seiten):**
  - Neue Farb-Tokens (Grafit-Flächen, Blau als Interaktions-Akzent). Grün, Gelb und Rot sind nur noch Status.
  - Ruhigere Navigation (Akzentbalken statt grüner Pille), Kopfzeile mit Markenzeichen.
  - Seitenköpfe mit Kurzbeschreibung, Kacheltitel ohne Großbuchstaben.
  - Filterleisten als Karte, weiche Status-Badges, einheitliche Felder (36 px) mit eigenem Pfeil, ruhigere Tabellen.
  - Status-Balken in der Übersicht.
- **Diagramme:** Alle Werteachsen zeigen deutsche Zahlen („2.000“ statt „2,000“; `charts/locale.ts`, zentral im `Chart`-Wrapper) und nutzen die App-Schrift. Die Kategorie-Palette wurde gegen die neue Kachelfläche geprüft (dataviz-Validator, alle Checks grün). Das Grau „nicht bewertet“ im hellen Modus wurde für 3:1 Kontrast abgedunkelt.

**Geprüft:**
- `scripts/check.sh` grün: Backend 427 Tests, Simulator 52, Dashboard 75. Playwright (gemockt) 9 von 9 grün; ein Test fand das Filterfeld „Zeitraum“ doppelt, deshalb heißt die Kennzahlen-Kachel jetzt „Auswertung“.
- Stack: Nord-1 über die neue Turbinen-Seite positioniert und auf der Karte sichtbar (auf einem Feld östlich von T4).
- Im Browser in dunklem und hellem Design: Power Curve, Übersicht, Cockpit, Park-Vergleich, Messwerte, Pipeline und Turbinen. Keine Konsolenfehler.

### M13 – Leitwarten-Layout, Exporte und Berichte – umgesetzt (Branch `feature/ui-reporting`, nicht gemergt)

**Umfang (SPEC §8 „Berichte & Export“, „Exporte (M13)“, „Layout (M13)“):**
- **Layout:** volle Breite mit 12er-Raster (2 Spalten ab 1440 px, 3 ab 1920 px), neue Flächen-Tokens, `tabular-nums`, Einheiten klein und gedämpft. Jede Filterseite hat eine sticky Kopfleiste (`PageHeader`) mit Turbine, Zeitraum und Export-Menü.
- **Kontext-Exporte:** Messwerte (CSV der 10-min-Bins, JSON, Windrose PNG/SVG), Power Curve (CSV, PNG), Park (XLSX mit zwei Blättern, CSV), Events (CSV, Wartungsprotokoll als Druck/PDF). CSV: UTF-8-BOM, Semikolon, Dezimalkomma, CRLF. XLSX und ZIP mit `fflate` 0.8.2; Parquet bewusst nicht (JSON stattdessen, SPEC).
- **Seite „Berichte & Export“ (`/reports`):** Zeitraum-Presets und frei, Turbinenauswahl, Module (KPI, IEC-Zeitanteile, Verluste, Events, Kennlinien). Lange Zeiträume werden in Stücke ≤ `min(PARK_DAILY_MAX_DAYS, INSIGHTS_MAX_DAYS)` zerlegt und zusammengeführt. A4-Vorschau (hell) mit Kopf, KPIs, Tabellen und Prüfvermerk; „Als PDF speichern“ druckt nur das Dokument, „Komplettpaket als ZIP“ enthält `bericht.html` und 6 CSV-Dateien. Neue Variable `DASHBOARD_REPORT_TIMEOUT_S`.
- **UI-Korrekturen:** Übersicht mit allen Turbinen in bis zu 5 Spalten und einheitlichen Status-Begriffen Normal/Warnung/Kritisch/Offline; Cockpit als Bento-Raster, Heatmap ohne Überlappung von Achse und Legende; Messwerte mit Diagrammen links (8) und sticky Windrose und Kennzahlen rechts (4).

**Geprüft:**
- Lokal (Node 24): `tsc`, `eslint` ohne Befund, Vitest 98 von 98 (neu: `export.test.ts` mit 17 Tests sowie Export- und Berichtstests in `views.test.tsx`), `next build` grün.
- Im Browser (1920 px, gemockte API): alle Seiten; alle vier Messwerte-Exporte erzeugen korrekte Dateien; ZIP-Inhalt geprüft; „Als PDF speichern“ druckt nur das Berichtsdokument (Betriebsbericht, KPI-Zusammenfassung, Diagnose-Events, Prüfvermerke) und räumt danach auf.
- **Noch offen:** `scripts/check.sh`, Playwright und der Stack-Test. Die Docker-Engine lieferte während der Arbeit HTTP 500, deshalb liefen diese Prüfungen nicht.

### M13b – Gestaltungssystem und Übersicht nach Dringlichkeit – umgesetzt (Branch `feature/ui-reporting`)

**Anlass:** Rückmeldung, das Dashboard wirke „vibe-coded“: alles gleich wichtig, viel Farbe, Karten in Karten, uneinheitliche Maße.

**Umfang (SPEC §8 „Gestaltungssystem (M13b)“):**
- **Übersicht:** oben der Satz „3 von 5 Turbinen brauchen Aufmerksamkeit“ mit Kurzfakten, darunter nur die auffälligen Turbinen (Status, Ursache, Abweichung, seit wann, Links zu Cockpit und Kennlinie). Die fünf Tacho-Karten und vier KPI-Kacheln sind durch eine ruhige Tabelle „Alle Turbinen“ neben der Karte ersetzt. `DeviationGauge` entfällt.
- **Farbe:** „Normal“ neutral (auch Karte, Komponenten, Zeitanteil „Volle Leistung“), geschlossene Events ohne Farbe, Leistungs-Tacho blau statt orange.
- **System:** Schrift-, Abstands- und Diagrammhöhen-Tokens; alle Bildschirm-Stile darauf umgestellt (Druck-Stile bleiben in pt). Erklärtexte unter den Seitentiteln entfernt.
- **Diagramme:** zentrale ruhigere Achsen und Tooltips (`charts/style.ts`), Linienbeschriftung am Ende statt Legende (Temperaturverlauf, tägliche Energie bei ≤ 4 Turbinen).
- **Datenstand:** Kopfzeile „Datenstand vor 3 min“ (`DataAge`).

**Geprüft:** `tsc`, `eslint`, Vitest 98 von 98, `next build`; im Browser gegen den laufenden Stack (1600 px, dunkel und hell): Übersicht, Cockpit, Messwerte, Power Curve, Park, Events.

### M14 – Landing Page und Demo-Anmeldung – umgesetzt (Branch `feature/ui-reporting`)

**Anlass:** Wunsch nach einer Startseite im Stil eines Produktauftritts mit Anmeldung. Entscheidung des Nutzers: Landing Page auf `/`, ein gemeinsamer Zugang `admin` / `admin` für alle, nach der Anmeldung direkt ins Dashboard.

**Umfang (SPEC §8 Seiten 0 und 1):**
- **Routen:** Dashboard-Seiten in der Gruppe `src/app/(app)` mit eigenem Layout (Navigation); die Übersicht zieht nach `/uebersicht`. Startseite und `/anmelden` ohne Navigation.
- **Landing Page:** Anlage als SVG (Rotor dreht langsam, steht bei „reduzierter Bewegung“), Überschrift mit Verlauf, zwei Glas-Karten mit Live-Daten aus `/api/v1/turbines` (Anteil „Normal“, Abweichung je Turbine mit Schwelle), Funktionen und Ablauf. Immer dunkel, gleiche Schrift- und Abstands-Tokens.
- **Anmeldung:** Server Action prüft gegen `DASHBOARD_LOGIN_USER` / `DASHBOARD_LOGIN_PASSWORD` (zeitkonstant), setzt ein HttpOnly-Cookie mit HMAC (`DASHBOARD_SESSION_SECRET`, leer = zufällig je Start). `src/proxy.ts` (Next-16-Nachfolger der Middleware) leitet ohne gültiges Cookie auf `/anmelden?next=…` um; Rücksprung nur auf Pfade dieser Seite. „Abmelden“ in der Kopfzeile.
- **Gateway:** `Host $http_host` statt `$host` (mit Port). Sonst lehnt Next.js die Server Action ab, weil Origin (`localhost:8080`) und Host (`localhost`) nicht passen.
- **Grenze:** nur eine Sperre der Oberfläche; die API bleibt offen.

**Geprüft:** `tsc`, `eslint`, Vitest 102 von 102 (neu: `session.test.ts`); Playwright gemockt 11 von 11 (neu: Landing Page, Sperre mit Fehlversuch, Rücksprung, Abmelden; alle Seiten mit Anmeldung); Stack über das Gateway: `/` und `/healthz` offen, Dashboard-Seiten leiten um, Anmeldung führt zur angeforderten Seite.

**Nachtrag M14b – längere Landing Page mit Wind-Animationen:**
- **Hero:** Windströmungslinien ziehen über das Bild, Scroll-Hinweis.
- **Neue Abschnitte** (blenden beim Scrollen ein): „Park live“ (je Turbine ein kleines Windrad, Rotor steht bei „Offline“, Status und Abweichung aus der API), „Vom Windstoß zur Diagnose“ (Datenfluss mit wandernden Paketen), „Was die Kennlinie verrät“ (Skizze ohne Achsenwerte, Kurve zeichnet sich, einige Punkte fallen unter die Toleranz), vier Ursachen mit animierten Symbolen und Texten aus `EXPLANATIONS`, sechs Funktionsseiten, Technik, Abschluss mit Aufruf und Fußzeile.
- **Bewegung:** Alle Animationen stehen bei „reduzierter Bewegung“ still.
- **Geprüft:** `tsc`, `eslint`, Vitest 102 von 102. Playwright gemockt 11 von 11; der Landing-Test prüft jetzt auch ein Windrad je Turbine und vier Ursachen. Sichtprüfung im Stack bei 1440 px und 375 px, ohne horizontales Scrollen.

### Deployment auf AWS Lightsail (Branch `feature/deploy-lightsail`)

**Anlass:** Demo für Dozent und Freunde. Entscheidung des Nutzers: AWS Lightsail (vorhandenes AWS-Guthaben), ein Server mit Docker Compose.

**Umfang (SPEC §9):**
- `deploy/docker-compose.prod.yml`: Caddy auf 80/443 vor dem Gateway, Gateway und RabbitMQ-Verwaltung nur auf `127.0.0.1` (`ports: !override`).
- `deploy/Caddyfile`: HTTPS mit automatischem Zertifikat für `WINDMON_DOMAIN` (neu in `.env.example`; `check_env.py` liest jetzt auch die Server-Datei).
- `deploy/setup-server.sh`: Docker aus dem offiziellen apt-Repository, Log-Rotation, 2 GB Swap.
- `deploy/make-env.sh`: `.env` mit neuen Passwörtern, Domain (Standard `<IP>.sslip.io`) und `COMPOSE_FILE`.
- `deploy/README.md`: Anleitung auf Deutsch.
- Gateway reicht `X-Forwarded-Proto` des Proxys weiter; das Anmelde-Cookie bekommt hinter HTTPS `Secure`.

**Geprüft:** lokal mit der Server-Ergänzung und `WINDMON_DOMAIN=localhost` (Caddy mit lokalem Zertifikat):
- HTTPS 200, http → https (308), Dashboard-Seite → `/anmelden` (307), API über HTTPS.
- Formular-Anmeldung über HTTPS: 303 mit Cookie `Secure; HttpOnly`.
- Gateway nur auf `127.0.0.1:8080`, RabbitMQ nur auf `127.0.0.1:15672`.
- `make-env.sh` in einer Kopie: neue Werte, bricht ab, wenn die `.env` schon existiert.
- `tsc`, `eslint`, Vitest 102 von 102, Playwright gemockt 11 von 11, `check_env` OK.

**Nicht geprüft:** `setup-server.sh` auf einem echten Ubuntu-Server (nur Syntax), ein Let's-Encrypt-Zertifikat (braucht eine öffentliche IP).

**Beobachtung:** Anmeldung **ohne JavaScript** (reines Formular) führt immer zur Übersicht statt zur angeforderten Seite; mit JavaScript stimmt der Rücksprung (e2e). Unabhängig vom Deployment, gleiches Verhalten ohne Caddy.

## Offen / später zu klären
- **Ingest-Durchsatz (Hebel 2, nicht umgesetzt):** Reserve bis 5 Min ab Simulator-Start ca. 40 s. Falls M5/M6 das Budget sprengen: zweite Ingestion-Instanz oder Pipelining.
- **Laufzeit-Budget (§11), Hebel aus M4 (1, 3, 4 umgesetzt, siehe „Startzeit“):**
  1. *Startkette (~220 s):* Healthchecks mit `start_interval` (z. B. 1–2 s) und kürzeren Intervallen. Der Simulator könnte schon starten, sobald `ingestion` gestartet ist (`mandatory`-Publish schützt vor Verlust, sobald die Topologie deklariert ist). Größter Einzelhebel.
  2. *Ingest-Durchsatz (~1.050 Nachrichten/s; in M3 ohne Worker ~1.300):* zweite Ingestion-Instanz (`scale: 2`, Inserts sind idempotent), Pipeline (klassifizieren, während der vorige Batch eingefügt wird), größere Batches.
  3. *Aggregations-Takt:* `AGGREGATION_INTERVAL_S` z. B. auf 10 s (Leerläufe kosten wenige ms) oder eine Aggregation, die der Consumer anstößt, sobald die Watermark eine Bin-Grenze überschreitet. Spart bis zu 60 s am Ende.
  4. *Backfill-Start auf das Bin-Raster legen (Simulator):* vermeidet den unvollständigen ersten Bin.
- **Neustart des Simulators** wiederholt den Backfill ab `now − 8 Tage`. Bereits vorhandene Zeitstempel werden per `ON CONFLICT` ignoriert; der Werteverlauf ist aber an den neuen Startpunkt gebunden.
- `SIM_TURBINE_COUNT > 4` bricht derzeit mit Fehler ab, weil nur T1–T4 geseedet sind. Gesunde Turbinen T5+ (SPEC §7) brauchen Seed-Einträge (M6).
- **Simulator-Physik (Demo-Annahmen, bitte prüfen):** Windmittel 8 m/s, Streuung 2,5 m/s, Korrelationszeit 2 h, Tagesgang ±1,5 m/s mit Maximum 14 Uhr UTC, Abweichung je Turbine 0,5 m/s, Leistungsrauschen 2 %, Pitch oberhalb Nennwind 2°/(m/s), Yaw-Rauschen 2°, Generatortemperatur 35 °C + 30 °C × Auslastung.
- **M4-Hinweis:** Während eines DB-Ausfalls wird nichts eingefügt, die Watermark steht also still. Nach dem Ausfall kommen die Daten in Reihenfolge an; spät eintreffende Samples (C2) sind dadurch nicht zu erwarten.
- OpenAPI für `POST /ingest` beschreibt den Body nur textuell, weil er roh validiert wird. Ein Schema folgt in M7.
- Anzahl der Böen pro Tag („mehrmals täglich“): Wert in M6 festlegen und hier eintragen.
- T4: Modell für den Leistungsverlust durch ~8° Pitch-Fehlstellung (M6), als Demo-Annahme dokumentieren.
- Dashboard-Refresh-Intervall (M7).
- GitHub-Remote: `origin` (https://github.com/Ramez147/windmon.git), `main` steht dort auf M7.
- **Beobachtung für M5/M6:** `MIN_EXPECTED_POWER_PCT=5` ist im steilen Kennlinienbereich um 4 m/s empfindlich für Fehlalarme. 5 % Nennleistung (100 kW) werden genau bei 4 m/s erreicht, Bins mit mittlerem Wind < 4 m/s sind also nicht bewertbar. Treten im Stack Fehlalarme auf, kann der Wert auf 10 angehoben werden. Vorerst keine Änderung.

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

### M6-Entscheidungen (in SPEC §5.3/§7/§13 eingearbeitet)
- R2 braucht mindestens 3 Bins unterhalb Nennwind (sonst nicht bewertbar); Nennwind = erster Kennlinienpunkt mit Nennleistung (12 m/s).
- R1-Streuung = Stichproben-Standardabweichung der *vorzeichenbehafteten* Yaw-Bin-Mittel; die Schwelle gilt für den Median der Beträge.
- T4-Verlustmodell 2,5 %/° Pitch-Versatz bei jeder Windgeschwindigkeit, damit das Event nicht flattert, wenn einzelne Bins über Nennwind liegen.
- Böen als Zufallsprozess (im Mittel 4/Tag) mit eigenem Seed-Strom, damit sich das gesunde Wind-/Leistungsrauschen nicht verschiebt.
- Die Konfidenz wird auf 4 Stellen gerundet, damit der No-op-Vergleich mit der DB stabil ist.
- Ruff erlaubt den Gedankenstrich „–“ (Spec-Text der Fallback-Ursache).

### M5-Entscheidungen (in SPEC §3/§5.2 eingearbeitet)
- Event-`start_time` = Beginn des ersten Bins im auslösenden Fenster. Beispiel: Der Einbruch bei T3 −30 % beginnt um 15:10; das Fenster (15:00: 0 %, 15:10: 30 %) hat das Mittel 15 % > 12 %, also ist der Start 15:00. Bei T2 −20 % ist das Fenster-Mittel (0+20)/2 = 10 % kein Auslöser, also ist der Start 15:10.
- Stale-Close: `end_time` = Ende des letzten bewertbaren Bins. Die Zeit läuft nur über eintreffende Bins (Event-Time).
- Bei offenem Event wird pro bewertbarem Bin mit vollem Fenster fortgeschrieben (`EventContinued`) und `diagnose_event` angestoßen (B8).
- Analyse in einer Transaktion je Lauf (max. 1.000 Bins); ein Absturz verwirft den ganzen Lauf.

### M4-Entscheidungen (in SPEC §5.1 eingearbeitet)
- Filterpriorität bei mehreren Gründen: storm > low_wind > fault > status; dieselbe Reihenfolge löst Gleichstand beim häufigsten Grund eines Bins auf.
- Ungültige Bins: Mittelwerte, `status_flag` und `sample_count` über **alle** Rohsamples des Bins; gültige Bins über die nicht gefilterten. Ein Bin ohne jedes Rohsample erzeugt keine Zeile.
- Watermark-Gnadenfrist `AGGREGATION_GRACE_S=30`; Batch-Limit 500 Bins je Turbine und Lauf.
- Variablenname `RAW_RETENTION_DAYS` (wie SPEC §3) statt `RETENTION_DAYS`.
- **Analyse seriell pro Turbine (Vorbereitung M5):** eigene Queue `windmon.analysis`. `analyze_turbine(turbine_id)` wird als *Catch-up* gebaut: Es verarbeitet alle noch nicht analysierten Bins der Turbine in Event-Time-Reihenfolge. Dadurch ist die Reihenfolge der Task-Aufrufe egal, und doppelte Aufrufe sind harmlos. Den gegenseitigen Ausschluss pro Turbine sichert ein Postgres-Advisory-Lock pro Turbine (`pg_advisory_xact_lock`, blockierend) in M5. Alternativ kann M5 einen eigenen Worker mit `--concurrency 1` nur für `windmon.analysis` nutzen; die Queue-Trennung lässt beides offen. Für den Catch-up braucht M5 eine Markierung „analysiert“ pro Bin, z. B. eine Spalte `analyzed_at`.

### M3-Entscheidungen
- `SIM_TIME_FACTOR` = Tempolimit nur für den Backfill in simulierten Sekunden pro Echtzeit-Sekunde; **Default 0 = so schnell wie möglich**. Eine Drosselung ist dank Publisher Confirms und persistenter Queue nicht nötig.
- `SIM_BACKFILL_DAYS` akzeptiert Kommazahlen, z. B. 0,1 für schnelle Tests.
- Malformed-Nachrichten kommen *zusätzlich* zu den regulären Samples. Gültige Daten bleiben so lückenlos (wichtig für die 70-%-Regel und den Kill-Test).
- Nach M2 freigegeben: Für Zeitstempel in der Vergangenheit gibt es keine Untergrenze; bei unbekannter Turbine wird die Leistung nur gegen die Untergrenze geprüft.

### Spec-Auslegungen (freigegeben nach M1, in SPEC.md enthalten)
1. „Tag n“ = n-ter 24-h-Abschnitt ab Backfill-Start.
2. `filter_reason` eines ungültigen Bins = häufigster Filtergrund im Bin. War der Bin schon vor dem Filtern zu dünn, gilt `insufficient_samples`.
3. `end_time` eines geschlossenen Events = Ende des letzten Bins.
4. R4 „Yaw/Pitch/Temperatur unauffällig“ = R1–R3 lösen nicht aus.
5. Der Validator erhält Turbinen-Registry und aktuelle Uhrzeit als Kontext und bleibt pure.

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
