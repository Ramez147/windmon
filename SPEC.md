# WindMon – MVP-Spezifikation

> Zweck: Diese Datei ist der Auftrag an Claude Code und die **einzige verbindliche Quelle** für Anforderungen und fachliche Entscheidungen.
> Stand: 2026-11-03, inklusive aller in der Planungsphase getroffenen Entscheidungen (A1–A5, B1–B15, C1–C8). `PROGRESS.md` protokolliert Fortschritt und Entscheidungshistorie; bei Abweichungen gilt diese Spec.
> Code, Bezeichner, Kommentare und Commit-Messages auf **Englisch**; UI-Texte, Diagnose-Texte und README auf **Deutsch**.

---

## 0. Arbeitsweise (bitte zuerst lesen)

1. **Nicht alles in einem Rutsch bauen.** Lies diese Spec vollständig und erstelle dann zuerst einen Plan (Plan Mode): Verzeichnisstruktur, Meilensteine, offene Fragen. Warte auf meine Freigabe.
2. Arbeite die Meilensteine aus Abschnitt 12 **nacheinander** ab. Nach jedem Meilenstein: Tests und Linter ausführen, `docker compose up --build` prüfen, committen.
3. Domänenlogik (Validierung, Filter, Power-Curve-Analyzer, Diagnose-Regeln) wird als **reine Funktionen ohne I/O** geschrieben und **test-first** entwickelt (TDD). Datenbank, RabbitMQ und FastAPI sind dünne Adapter darum herum.
4. Erfinde keine Fachwerte. Wo diese Spec einen Wert festlegt, gilt er. Wo etwas fehlt oder widersprüchlich ist, frage nach, statt zu raten. Alle Schwellwerte kommen aus der Konfiguration (`.env`), nicht aus dem Code.
5. Halte `CLAUDE.md` (Befehle, Konventionen, Architektur-Kurzfassung) und `PROGRESS.md` (erledigt / offen / Entscheidungen) aktuell. Neue fachliche Entscheidungen werden **in diese Spec** eingearbeitet und in `PROGRESS.md` protokolliert.

---

## 1. Kontext und Ziel

**WindMon** ist ein transparentes, erklärbares Underperformance-Monitoring für Windkraftanlagen, gedacht für kleine Betreiber und Energiegenossenschaften, die sich Enterprise-Tools nicht leisten wollen. Kernversprechen: **nicht nur *dass*, sondern *warum*** – regelbasierte, nachvollziehbare Diagnose statt Blackbox-KI.

Der MVP wird ausschließlich mit **simulierten SCADA-Daten** betrieben und soll die gesamte Kette zeigen: Datenstrom → Validierung → Aufbereitung → Soll/Ist-Vergleich → Event → erklärbare Ursache → Dashboard.

**Nicht Teil des MVP:** Authentifizierung/Rollen, echte SCADA-Anbindung (OPC UA, Modbus), Machine Learning, Mehrmandantenfähigkeit, Alarmierung per E-Mail/SMS, Kubernetes.

---

## 2. Architektur

Hybride Architektur: ereignisgesteuerter Datenstrom (RabbitMQ) plus modulares FastAPI-Backend und relationale Persistenz (PostgreSQL).

```
Simulator ──AMQP──> RabbitMQ ──> Ingestion-Consumer ──> raw_telemetry (Postgres)
 (Backfill 8 Tage,     │                                      │
  dann Echtzeit)       │                                      ▼
   POST /ingest ───────┘ (gleicher Validator,     Celery Beat (jede Minute)
   ungültig ──> DLQ       gleiche Queue)                      │
                                   Aggregation + Schutzfilter (10-Min-Bins, Event-Time)
                                                              ▼
                                  telemetry_data ──Task-Chain──> Power-Curve-Analyzer
                                                              │ Event?
                                                              ▼
                                                   Diagnostic Engine ──> diagnostic_log
Browser ──HTTP──> Gateway (Nginx) ─┬─ /     ──> Dashboard (Next.js)
                                   └─ /api/ ──> Backend-API ──> Postgres
```

### Services (docker-compose)

| Service | Image / Build | Aufgabe |
|---|---|---|
| `gateway` | nginx:1.27-alpine | Reverse Proxy, Port 8080 → 80. `/` → dashboard, `/api/` → backend (Pfad unverändert durchgereicht). `/_next/static` lange und unveränderlich gecacht, HTML und API ohne Cache |
| `migrate` | `./backend` (One-Shot) | Alembic-Migration auf `head`, danach idempotenter Seed. Läuft einmal und beendet sich; abhängige Services warten per `condition: service_completed_successfully` |
| `backend` | `./backend` | FastAPI-API (nur Lesen + `POST /ingest`) |
| `ingestion` | `./backend` (anderer Command) | AMQP-Consumer: validieren, persistieren, ack/nack |
| `worker` | `./backend` (Celery) | Aggregation, Analyse, Diagnose |
| `beat` | `./backend` (Celery Beat) | periodische Tasks |
| `simulator` | `./simulator` | SCADA-Simulator, publiziert nach RabbitMQ |
| `dashboard` | `./dashboard` | Next.js (standalone, Node 22, non-root), intern Port 3000, nur über das Gateway erreichbar, Healthcheck `/healthz` |
| `rabbitmq` | rabbitmq:3-management | Broker, Management-UI auf 15672 |
| `postgres` | postgres:16-alpine | Persistenz, Volume |

Build-Context für alle Images ist das **Repo-Root** (damit `db/seed/` erreichbar ist). Alle langlaufenden Services mit **Healthchecks**; `depends_on` mit `condition: service_healthy`. Verbindungsaufbau zu RabbitMQ/Postgres mit Retry und Backoff.

### Stack

Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x (+ Alembic-Migrationen, Treiber psycopg 3), aio-pika oder pika für AMQP, Celery (Broker: RabbitMQ, **kein Result-Backend**), pytest, ruff, mypy, GitHub Actions (Lint + Tests).

Dashboard: Next.js (App Router), TypeScript strict, SWR, ECharts (modularer Import), API-Typen per openapi-typescript aus dem OpenAPI-Schema, Vitest + React Testing Library, Playwright, ESLint. Feste Versionen mit Lockfile.

### Projektstruktur (Monorepo)

```
windmon/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI-Router
│   │   ├── core/           # Config (pydantic-settings), Logging, DB-Engine
│   │   ├── schemas/        # Pydantic-Modelle (Eingang/Ausgang)
│   │   ├── models/         # SQLAlchemy-Modelle
│   │   ├── repositories/   # DB-Zugriff (Repository Layer)
│   │   ├── ingestion/      # Consumer, Publisher, DLQ-Handling
│   │   ├── preprocessing/  # Schutzfilter, 10-Min-Aggregation (pure)
│   │   ├── analysis/       # PowerCurveAnalyzer (pure)
│   │   ├── diagnostics/    # Regelkatalog (pure)
│   │   ├── seed/           # Seed-Parser (pure) + Loader
│   │   └── tasks/          # Celery-Tasks (dünne Adapter)
│   ├── alembic/
│   ├── tests/              # unit/ (ohne DB) und integration/ (gegen Postgres)
│   ├── Dockerfile
│   └── pyproject.toml
├── simulator/
├── dashboard/
├── gateway/nginx.conf
├── db/seed/                # Stammdaten + Referenz-Leistungskurve
├── scripts/check.sh  scripts/smoke_test.sh
├── .github/workflows/ci.yml
├── docker-compose.yml
├── .env.example            # alle Variablen dokumentiert; .env nicht committen
├── SPEC.md  CLAUDE.md  PROGRESS.md  README.md
```

---

## 3. Datenmodell (PostgreSQL 16)

Alle Zeitstempel als `TIMESTAMPTZ` (UTC), **nicht** als String. Primärschlüssel UUID. Aufzählungen (`status_flag`, `filter_reason`, `severity`, `status`) als `VARCHAR` mit `CHECK`-Constraint.

### Turbine
`id`, `name` (unique), `location`, `cut_in_speed_ms` (Float, Default 3.0), `cut_out_speed_ms` (Float, Default 25.0), `rated_power_kw` (Float), `latitude`, `longitude` (Float, nullable, WGS84 in Grad, M12; nur beide oder keine; Breite −90 … 90, Länge −180 … 180).

**Koordinaten (M12):** Die Seed-Turbinen T1–T4 stehen an **erfundenen Demo-Koordinaten** auf Ackerflächen im Friedrichskoog (Dithmarschen), in einer leicht versetzten Reihe mit ca. 450 m Abstand; zusätzliche Seed-Turbinen (T5+) setzen die Reihe nach Osten fort. Der Seed ergänzt Koordinaten bestehender Seed-Turbinen nur, wenn sie noch fehlen (bestehende Werte werden nicht überschrieben). Über die API angelegte Turbinen können Koordinaten mitbringen; die Position jeder Turbine lässt sich später über `PUT /turbines/{id}/position` (Seite „Turbinen“) setzen oder entfernen. Ohne Koordinaten erscheinen sie nicht auf der Karte, sondern in einer Liste darunter.

Turbinen entstehen auf zwei Wegen: über den Seed (`db/seed/turbines.json`, feste UUIDs) oder zur Laufzeit über `POST /api/v1/turbines` (§6, M9, UUID vom Server). Beide Wege prüfen dieselben Regeln (Cut-in < Cut-out, Nennleistung > 0, Kennlinie mit ≥ 2 streng steigenden Stützpunkten, die bei der Nennleistung endet).

### PowerCurvePoint (Soll-Kennlinie)
`id`, `turbine_id` (FK), `wind_speed_ms`, `power_kw`. Unique (`turbine_id`, `wind_speed_ms`). Die Soll-Leistung wird per **linearer Interpolation** zwischen den Stützpunkten berechnet; oberhalb Nennwind konstant `rated_power_kw`.

**Seed:** generische, **simulierte** 2-MW-Kennlinie (Cut-in 3 m/s, Nennwind 12 m/s, 2000 kW, Stützpunkte in 1-m/s-Schritten), für alle Turbinen gleich. Sie ist keine Herstellerkurve und wird in Seed-Datei und README als „generisch/simuliert" gekennzeichnet.

### RawTelemetry (technische Zwischentabelle)
Die validierten Rohsamples, Eingabe für die Aggregation. Felder: `id`, `turbine_id` (FK), `timestamp`, `wind_speed_ms`, `active_power_kw`, `pitch_angle_deg`, `generator_temp_c`, `yaw_error_deg`, `status_flag`, `wind_direction_deg`, `rotor_speed_rpm`, `ambient_temp_c` (die drei letzten nullable, M10), `received_at`. **Unique (turbine_id, timestamp)** für Idempotenz (`ON CONFLICT DO NOTHING`). Aufbewahrung konfigurierbar (`RAW_RETENTION_DAYS`, Default **14 Tage**, Cleanup-Task).

### TelemetryData (10-Minuten-Bins)
`id`, `turbine_id` (FK), `timestamp` (Beginn des Bins), `wind_speed_ms`, `active_power_kw`, `pitch_angle_deg`, `generator_temp_c`, `yaw_error_deg`, `status_flag`, `wind_direction_deg`, `rotor_speed_rpm`, `ambient_temp_c` (nullable, M10), `sample_count` (Int), `is_valid` (Bool), `filter_reason` (nullable: `storm` | `low_wind` | `status` | `fault` | `insufficient_samples`), `deviation_pct` (Float, nullable), `analyzed_at` (TIMESTAMPTZ, nullable; gesetzt, sobald die Power-Curve-Analyse den Bin verarbeitet hat). Unique (turbine_id, timestamp).

**Alle** Bins werden gespeichert, auch gefilterte (`is_valid = false`, `filter_reason` gesetzt). Es gilt: `is_valid = true` ⇔ `filter_reason IS NULL`. `deviation_pct` ist nur bei gültigen, bewertbaren Bins gesetzt (siehe §5.2).

**Zusätzliche SCADA-Größen (M10):** `wind_direction_deg` (Windrichtung, aus der Wind kommt, 0° = Nord, im Uhrzeigersinn), `rotor_speed_rpm` (Rotordrehzahl), `ambient_temp_c` (Außentemperatur). Sie sind optional, damit bestehende Datenquellen gültig bleiben; im Bin ist ein Wert `NULL`, wenn kein Sample des Bins ihn liefert. Sie fließen **nicht** in Filter, Analyse oder Diagnose ein, sondern dienen der Darstellung.

**Komponenten-Temperaturen (M11):** `main_bearing_temp_c` (Hauptlager) und `gearbox_oil_temp_c` (Getriebeöl), optional und nullable wie die M10-Größen, in `raw_telemetry` und `telemetry_data` (Bin-Mittelwert). Sie fließen nicht in Filter, Analyse oder Diagnose ein, sondern in die Komponentenansicht des Anlagen-Cockpits (§6, §8).

> Hinweis: Die Anforderung „Yaw-Error > 8°" ist ohne Yaw-Messwert nicht umsetzbar – deshalb die Spalte `yaw_error_deg` (Abweichung Gondelrichtung zu Windrichtung).

### UnderperformanceEvent
`id`, `turbine_id` (FK), `start_time`, `end_time` (nullable), `deviation_pct` (Float), `severity` (`low` | `medium` | `high`), `status` (`open` | `closed`), `reopen_count` (Int, Default 0), `closed_stale` (Bool, Default false).
- Pro Turbine höchstens **ein offenes Event** (partieller Unique-Index); hält die Abweichung an, wird es fortgeschrieben (Dedupe), sonst geschlossen.
- `status = open` ⇔ `end_time IS NULL`.
- **Zusammenführung:** Ein Event, das innerhalb von `EVENT_MERGE_GAP_HOURS` (Default 24 h, Event-Time) nach seinem Schließen erneut auslösen würde, wird wieder geöffnet statt neu angelegt (`reopen_count + 1`, siehe §5.2).
- `deviation_pct` = **Maximum** des Fenster-Mittelwerts über die gesamte Laufzeit des Events. `severity` folgt diesem Maximum und steigt daher nur, sie sinkt nie.

### DiagnosticLog
`id`, `event_id` (FK), `root_cause` (String, deutsch, z. B. „Fehlausrichtung der Gondel (Yaw-Error)"), `confidence_score` (Float 0–1), `indicator_details` (String, deutsch, **mit konkreten Messwerten und Schwellen**), `created_at`. Pro Event 1..n Einträge, absteigend nach Konfidenz sortiert. Bei jeder Neudiagnose werden die bisherigen Einträge des Events **in einer Transaktion ersetzt**.

---

## 4. Nachrichtenformat, Messaging, Validierung

**Payload (JSON):**
`turbine_id` (UUID), `timestamp` (ISO-8601, **mit Zeitzone**), `wind_speed_ms`, `active_power_kw`, `pitch_angle_deg`, `generator_temp_c`, `yaw_error_deg`, `status_flag`; optional (M10) `wind_direction_deg`, `rotor_speed_rpm`, `ambient_temp_c`, (M11) `main_bearing_temp_c`, `gearbox_oil_temp_c` (fehlend oder `null` erlaubt).

**Pydantic-Regeln (streng, `extra="forbid"`):**

| Feld | Regel |
|---|---|
| `wind_speed_ms` | 0 … 60 (negativ → ungültig) |
| `active_power_kw` | −50 … 1,2 × `rated_power_kw` |
| `pitch_angle_deg` | −5 … 95 |
| `generator_temp_c` | −40 … 200 |
| `yaw_error_deg` | −180 … 180 |
| `wind_direction_deg` | 0 … < 360 (M10) |
| `rotor_speed_rpm` | 0 … `VALIDATION_ROTOR_SPEED_MAX_RPM` (Default 30, M10) |
| `ambient_temp_c` | `VALIDATION_AMBIENT_TEMP_MIN_C` … `VALIDATION_AMBIENT_TEMP_MAX_C` (Default −40 … 50, M10) |
| `main_bearing_temp_c`, `gearbox_oil_temp_c` | wie `generator_temp_c` (M11) |
| `status_flag` | `OPERATING`, `STOPPED`, `MAINTENANCE`, `CURTAILED`, `FAULT` |
| `timestamp` | Pflicht, tz-aware, höchstens 5 Min in der Zukunft **gegenüber der Wanduhr** |
| `turbine_id` | muss in `Turbine` existieren, sonst ungültig |
| alle Floats | kein `NaN`/`Inf` |

Der Validator bleibt **pure**: Die Turbinen-Registry (Existenz und `rated_power_kw` je Turbine) und die aktuelle Uhrzeit werden ihm als Kontext übergeben. Consumer und API halten die Registry in einem In-Memory-Cache mit periodischem Refresh.

**RabbitMQ:** Exchange `telemetry` → Queue `telemetry.raw` (durable) mit Dead-Letter-Exchange `telemetry.dlx` → Queue `telemetry.dlq`. Nachrichten sind persistent.
- **Ungültige Nachrichten** (inkl. nicht parsebares JSON) publiziert der Consumer selbst an `telemetry.dlx`, mit Fehlergrund im Header `x-error-reason`. Danach ack auf das Original. Zusätzlich wird ein Error-Log geschrieben, die Nachricht wird **nicht** analysiert.
- **Erfolg:** ack.
- **Vorübergehende Fehler** (z. B. DB nicht erreichbar): `nack(requeue=True)`, **nicht** in die DLQ.

**API-Pfad:** `POST /api/v1/ingest/telemetry` nutzt denselben Validator. Gültig → in dieselbe Queue publizieren (HTTP 202). Ungültig → HTTP 422 und ebenfalls in die DLQ.

**Abnahme:** Validierung einer Nachricht < 200 ms.

---

## 5. Fachliche Kernlogik

### 5.1 Preprocessing und Schutzfilter (läuft als Celery-Task, pure Funktionen)

Celery Beat startet alle `AGGREGATION_INTERVAL_S` (Default 10 s) `aggregate_closed_bins`: Für jede Turbine werden alle **abgeschlossenen** 10-Minuten-Bins (Raster :00, :10, :20 … auf dem Sample-Zeitstempel) aus `raw_telemetry` aggregiert.

**Abschluss per Event-Time (Watermark):** Ein Bin gilt als abgeschlossen, sobald der späteste Zeitstempel derselben Turbine in `raw_telemetry` mindestens Bin-Ende + `AGGREGATION_GRACE_S` (Default 30 s) erreicht. Die Wanduhr spielt für die Aggregation keine Rolle. Rohsamples, die nach der Aggregation ihres Bins eintreffen (Nachzügler), werden in `raw_telemetry` gespeichert, der Bin wird aber **nicht** neu aggregiert; die Ingestion protokolliert sie mit Zähler.

**Ausführung:** `aggregate_closed_bins` überlappt nie (Postgres-Advisory-Lock), ist idempotent (`ON CONFLICT DO NOTHING`) und arbeitet in Batches von höchstens `AGGREGATION_MAX_BINS_PER_RUN` Bins je Turbine. Bleiben danach abgeschlossene Bins offen, stößt sich der Task sofort selbst neu an. Für jede Turbine mit neuen Bins folgt `analyze_turbine` auf einer eigenen Celery-Queue.

**Schutzfilter, pro Rohsample, vor dem Mitteln:**
- `wind_speed_ms > cut_out_speed_ms` → Sturm-Schutzabschaltung, ausfiltern (auch bei 0 kW, unabhängig vom Status) – Grund `storm`
- `wind_speed_ms < cut_in_speed_ms` → Schwachwind, ausfiltern – Grund `low_wind`
- `status_flag` ∈ {`STOPPED`, `MAINTENANCE`, `CURTAILED`} → ausfiltern – Grund `status`
- `status_flag` = `FAULT` → ausfiltern – Grund `fault` (eine gemeldete Störung ist keine unerkannte Underperformance)

Treffen mehrere Gründe auf ein Sample zu, gilt die Reihenfolge `storm` > `low_wind` > `fault` > `status`. Die Windfilter greifen also unabhängig vom `status_flag`.

**Bin-Gültigkeit:** Erwartete Samples pro Bin = 600 s / `EXPECTED_SAMPLE_INTERVAL_S` (Default 10 s simulierte Zeit, also 60). Ein Bin ist gültig, wenn nach dem Filtern mindestens `MIN_SAMPLES_PER_BIN_PCT` (Default 70 %, also ≥ 42 von 60) der erwarteten Samples übrig bleiben. Sonst wird er mit `is_valid = false` gespeichert und **nicht** analysiert.
- `filter_reason` eines ungültigen Bins: der häufigste Filtergrund. Gleichstand wird über die Reihenfolge oben aufgelöst. Lagen schon vor dem Filtern zu wenige Samples vor, gilt `insufficient_samples`.
- Mittelwerte und `sample_count`: bei gültigen Bins über die nicht gefilterten Samples, bei ungültigen über alle Rohsamples des Bins, damit gefilterte Phasen darstellbar bleiben.
- `status_flag` = häufigster Wert, über dieselbe Sample-Menge.
- M10-Größen über dieselbe Sample-Menge, aber nur über Samples, die den Wert liefern (sonst `NULL`). `wind_direction_deg` als **Kreismittel** (atan2 der mittleren Sinus- und Kosinusanteile, 0 … < 360), damit 350° und 10° zu 0° statt 180° werden.
- Ein Bin ganz ohne Rohsamples erzeugt keine Zeile.
- `deviation_pct` bleibt bis zur Analyse (§5.2) NULL.

Gefilterte Bins dürfen **nie** ein Event auslösen.

### 5.2 Power-Curve-Analyzer

Läuft per **Task-Chain** direkt nach jedem Aggregationslauf für jeden neu gespeicherten gültigen Bin.

`P_soll = interpolate(PowerCurvePoint, wind_speed_ms des Bins)` (Interpolation beim **mittleren** Wind des Bins). Unterhalb `cut_in_speed_ms` ist `P_soll = 0`, oberhalb des letzten Stützpunkts `rated_power_kw`.

`deviation_pct = (P_soll − P_ist) / P_soll × 100`, nur berechnet (und am Bin gespeichert), wenn `P_soll ≥ MIN_EXPECTED_POWER_PCT` (Default 5 %) der Nennleistung. Ein solcher Bin heißt **bewertbar**.

**Glättung / Böenschutz:** gleitendes Fenster über die letzten `ANALYSIS_WINDOW_BINS` (Default **2**) **gültigen und bewertbaren** Bins. Nicht bewertbare und gefilterte Bins zählen nicht zum Fenster. Liegen zwischen zwei Fenster-Bins mehr als `ANALYSIS_MAX_GAP_BINS` (Default 3 Bins = 30 Min) Abstand, wird das Fenster zurückgesetzt. Ein Event wird ausgelöst, wenn das Fenster voll ist und der **Fenster-Mittelwert der Abweichung > 12 %** (`DEVIATION_THRESHOLD_PCT`) liegt. Eine kurze Böe (z. B. 15 % Abweichung für < 5 Min) verschwindet im 10-Min-Mittel und im Fenster und löst **keinen** Alarm aus.

**Severity** (konfigurierbar, Untergrenze jeweils inklusive): `low` [12, 20) % · `medium` [20, 35] % · `high` > 35 %. Maßgeblich ist das Maximum des Fenster-Mittelwerts über die Event-Laufzeit; die Severity steigt nur.

**Ablauf:**
- Kein offenes Event und Fenster-Mittel > Schwelle → Event anlegen. `start_time` = Beginn des ersten Bins im auslösenden Fenster.
- **Ausnahme Zusammenführung:** Endet das letzte geschlossene Event der Turbine höchstens `EVENT_MERGE_GAP_HOURS` (Default 24 h, Event-Time) vor dem Beginn des auslösenden Fensters, wird stattdessen dieses Event wieder geöffnet: `status = open`, `end_time = NULL`, `start_time` bleibt, `deviation_pct` bleibt das Maximum, die Severity steigt nur, `reopen_count + 1`. Danach folgt eine neue Diagnose. Events, die wegen fehlender Daten geschlossen wurden (`closed_stale`), werden nie wieder geöffnet.
- Offenes Event → fortschreiben (`deviation_pct` = Maximum, Severity ggf. erhöhen).
- Event angelegt oder fortgeschrieben → Task `diagnose_event` anstoßen.
- Fenster-Mittel < `CLOSE_THRESHOLD_PCT` (Default **10 %**) → Event schließen (`end_time` = Ende des letzten Bins). Diese Hysterese zwischen 10 % und 12 % verhindert Flattern.
- Kommen für eine Turbine mit offenem Event nur gefilterte oder nicht bewertbare Bins, bleibt das Event offen. Nach `EVENT_STALE_CLOSE_HOURS` (Default 24 h, **nur Event-Time**, nie Wanduhr) ohne gültigen bewertbaren Bin wird es automatisch geschlossen; `end_time` = Ende des letzten bewertbaren Bins.
- Event-Erzeugung < 1 s ab „Bin gespeichert".

**Ausführung:** `analyze_turbine(turbine_id)` verarbeitet alle Bins mit `analyzed_at IS NULL` in Event-Time-Reihenfolge in einer Transaktion, seriell pro Turbine (Advisory-Lock je Turbine). Der Zustand (Fenster, offenes Event, letzter bewertbarer Bin) wird bei jedem Lauf aus der Datenbank rekonstruiert; dadurch sind Läufe idempotent und restart-sicher. Nach Eventstart oder -fortschreibung folgt `diagnose_event`.

### 5.3 Diagnostic Engine (regelbasiert, erklärbar)

Jede Regel ist eine eigene, einzeln testbare Funktion, die `(triggered, confidence, evidence)` liefert. Alle Schwellen aus der Konfiguration. Regeln beeinflussen sich **nicht** gegenseitig.

**Diagnose-Fenster:** die letzten max(`ANALYSIS_WINDOW_BINS`, `DIAGNOSIS_MIN_BINS`) gültigen Bins des Events (`DIAGNOSIS_MIN_BINS` Default 3). Die Engine wertet über dieses Fenster aus, nicht über einen Einzelwert. **Ausnahme R4:** R4 darf als einzige Regel über das Event-Fenster hinausschauen und nutzt die Historie der letzten 7 Tage.

**Zeitpunkt:** Diagnose bei Eventstart und bei jedem neuen Bin des offenen Events. Die bisherigen `DiagnosticLog`-Einträge des Events werden in einer Transaktion ersetzt.

| Regel | Auslöser (Default) | Ursache (`root_cause`) |
|---|---|---|
| R1 Yaw | Median(\|`yaw_error_deg`\|) > 8° (`DIAG_YAW_MEDIAN_DEG`) **und** Streuung < 3° (`DIAG_YAW_MAX_STD_DEG`). Streuung = Standardabweichung der Bin-Mittelwerte von `yaw_error_deg`. Erst ab 3 Bins im Diagnose-Fenster bewertbar | Fehlausrichtung der Gondel (Yaw-Error) |
| R2 Pitch | mittlerer Pitch-Winkel der Bins unterhalb Nennwind > Erwartungswert + Toleranz. Erwartungswert `EXPECTED_PITCH_BELOW_RATED_DEG` = 0°, Toleranz `DIAG_PITCH_TOLERANCE_DEG` = 5° | Pitch-Fehlstellung |
| R3 Temperatur | Mittelwert von `generator_temp_c` im Diagnose-Fenster > 95 °C (`DIAG_GEN_TEMP_MAX_C`). „Leistungsrückgang" ist durch das bestehende Event gegeben, es gibt keine eigene Schwelle | Generator-Überhitzung / Leistungsreduzierung |
| R4 Verschmutzung | moderate Abweichung (12–25 %, `DIAG_SOILING_MIN_PCT`/`DIAG_SOILING_MAX_PCT`), steigender Trend: Steigung der linearen Regression von `deviation_pct` aller gültigen Bins der letzten 7 Tage > 0,5 %/Tag (`DIAG_SOILING_TREND_PCT_PER_DAY`), R1–R3 lösen nicht aus (Yaw/Pitch/Temperatur unauffällig). Bei weniger als 7 Tagen Historie „nicht bewertbar" | Verschmutzung / Rotorblatt-Ineffizienz |
| Fallback | keine Regel greift | Unklare Ursache – manuelle Prüfung empfohlen (Konfidenz fest **0,2**, `DIAG_FALLBACK_CONFIDENCE`) |

**Konfidenz:** nachvollziehbar und im Code dokumentiert: `0,4 + 0,4 × min(1, Überschreitung) + 0,2 × Anteil stützender Bins`, begrenzt auf [0, 1]. Überschreitung relativ zur Schwelle: R1 (Median − 8°)/8°, R2 (Mittel − Grenze)/Toleranz, R3 (Mittel − 95 °C)/95 °C, R4 (Steigung − 0,5)/0,5. Kein Zufall, kein Modell.

**Bewertbarkeit:** R1–R3 brauchen mindestens `DIAGNOSIS_MIN_BINS` (3) Bins, R2 davon mindestens 3 unterhalb Nennwind. R4 braucht `DIAG_SOILING_HISTORY_DAYS` (7) Tage Daten der Turbine (erster Bin bis Ende des Diagnosefensters); die Regression nutzt alle bewertbaren Bins dieser 7 Tage. Nicht bewertbare Regeln erzeugen keinen Eintrag; ihr Grund erscheint im Text der Rückfall-Diagnose. Stimmt das Ergebnis mit den gespeicherten Einträgen überein, wird nichts geschrieben.

**`indicator_details`:** vollständige deutsche Sätze mit echten Zahlen, z. B.
„Mittlerer Yaw-Fehler 21,3° (Schwelle 8°) über 3 Messintervalle, Streuung 1,4°. Ist-Leistung im Mittel 17 % unter Soll-Kennlinie."
Mehrere zutreffende Regeln → mehrere `DiagnosticLog`-Einträge.

---

## 6. Backend-API (unter `/api/v1`)

`GET /health` · `GET /turbines` · `POST /turbines` · `GET /turbines/{id}` · `PUT /turbines/{id}/position` · `GET /turbines/{id}/telemetry?from&to` · `GET /turbines/{id}/power-curve` (Referenzkurve + Ist-Punkte inkl. Kennzeichnung gefilterter Bins und `filter_reason`) · `GET /events?turbine_id&severity&status` · `GET /events/{id}` (inkl. Diagnosen) · `GET /pipeline/status` (Queue-Tiefe und DLQ-Anzahl über die RabbitMQ-Management-API, letzter Bin und letzter Datenempfang je Turbine) · `POST /ingest/telemetry`.

Turbinen anlegen (M9):
- `POST /turbines` mit `name`, `location`, `cut_in_speed_ms`, `cut_out_speed_ms`, `rated_power_kw`, optional `latitude`/`longitude` (M12, beide oder keine) und `power_curve` (Liste aus `wind_speed_ms`/`power_kw`). Regeln wie beim Seed (§3), Name ohne führende/folgende Leerzeichen, 1–100 Zeichen, Standort 1–200 Zeichen.
- `PUT /turbines/{id}/position` (M12) mit `latitude` und `longitude` (beide gesetzt oder beide `null` zum Entfernen; Wertebereiche wie §3). Antwort: Stammdaten wie `GET /turbines/{id}`; unbekannte Turbine 404, ungültige Position 422.
- Antwort `201` mit den Stammdaten und der Kennlinie; ungültige Daten `422`, Name schon vergeben `409`.
- Turbine und Kennlinie werden in einer Transaktion geschrieben. Ändern und Löschen gibt es nicht (Messdaten, Events und Diagnosen hängen an der Turbine).
- `GET /turbines/{id}` liefert dieselben Stammdaten und die Kennlinie (u. a. für den Simulator und als Vorlage im Dashboard).
- Ingestion und `POST /ingest/telemetry` akzeptieren Messwerte der neuen Turbine nach dem nächsten Registry-Refresh (`REGISTRY_REFRESH_S`).

Erweiterungen M10:
- `/turbines/{id}/telemetry` liefert zusätzlich `wind_direction_deg`, `rotor_speed_rpm`, `ambient_temp_c` (nullable).
- `GET /park/daily?from&to` liefert je Turbine und **UTC-Tag** (pure Funktion, §5.2-Kennlinie):
  - `bins`, `operating_bins` (`status_flag = OPERATING`), `valid_bins`
  - `availability_pct` = `operating_bins / bins × 100`
  - `energy_kwh` = Σ Bin-Leistung × Bin-Dauer über alle Bins
  - `expected_kwh` und `actual_valid_kwh` = Σ Soll- bzw. Ist-Leistung × Bin-Dauer über die **gültigen** Bins; `lost_kwh` = `expected_kwh − actual_valid_kwh`
  - `mean_deviation_pct` = Mittel der gesetzten `deviation_pct` (sonst `null`)
  - Default-Zeitraum: die letzten `PARK_DAILY_DEFAULT_DAYS` (Default 8) Tage; Zeitraum höchstens `PARK_DAILY_MAX_DAYS` (Default 31) Tage, sonst 422.

Erweiterungen M11 (Anlagen-Cockpit):
- `/turbines/{id}/telemetry` liefert zusätzlich `main_bearing_temp_c`, `gearbox_oil_temp_c`.
- `GET /turbines/{id}/insights?from&to` (pure Funktion `app/analysis/insights.py`, Zeitraum wie `/park/daily` mit `INSIGHTS_DEFAULT_DAYS` = 8 und `INSIGHTS_MAX_DAYS` = 31, sonst 422; unbekannte Turbine 404):
  - `latest`: letzter Bin (Zeit, Wind, Leistung, Rotordrehzahl, alle Temperaturen) und `rated_power_kw`; `energy_kwh` über den Zeitraum.
  - `time_categories`: Stunden je Zeitkategorie, angelehnt an **IEC 61400-26-1** (zeitbasierte Verfügbarkeit). Zuordnung je Bin in dieser Reihenfolge: `FAULT` → Störung (forced outage); `MAINTENANCE` → geplante Wartung; `CURTAILED` → Abregelung; Filtergrund `storm`/`low_wind` oder `STOPPED` bei Wind über Cut-out → außerhalb Umweltspezifikation; übriges `STOPPED` → sonstiger Stillstand; `OPERATING` mit gültigem Bin und `deviation_pct` > `DEVIATION_THRESHOLD_PCT` → Teilleistung; sonst volle Leistung. Fehlende Bins zählen nicht (keine Kategorie „Information nicht verfügbar“). `availability_pct` = Anteil der Bins in volle Leistung, Teilleistung, außerhalb Umweltspezifikation und Abregelung.
  - `losses`: Energieverlust in kWh je Ursache, absteigend (Pareto). Soll-Leistung = Kennlinie am Bin-Wind (über Cut-out 0). Störung, Wartung, Abregelung, sonstiger Stillstand: Soll − Ist; Unterleistung: Soll − Ist der gültigen Bins über der Schwelle. Ursachen ohne Verlust entfallen.
  - `daily`: je UTC-Tag Mittel und Maximum von Generator-, Hauptlager-, Getriebeöl- und Außentemperatur, Energie und Stunden mit Unterleistung (gültige Bins über der Schwelle).
  - `heatmap`: je UTC-Tag und Stunde der Anteil bewertbarer Bins (`deviation_pct` gesetzt) über der Schwelle in % (`null` ohne bewertbaren Bin).
  - `components`: Zustand von Rotorblättern, Pitchsystem, Gierantrieb, Hauptlager, Getriebe und Generator: `critical`, wenn die Hauptursache der Diagnose des offenen Events die Komponente betrifft (R4 → Rotorblätter, R2 → Pitchsystem, R1 → Gierantrieb, R3 → Generator); sonst `warning`, wenn das Maximum der Komponententemperatur in den letzten 24 h vor dem neuesten Bin die Warngrenze überschreitet (`TEMP_WARN_MAIN_BEARING_C` 60 °C, `TEMP_WARN_GEARBOX_OIL_C` 70 °C, Generator `DIAG_GEN_TEMP_MAX_C`); `unknown` ohne Messwert; sonst `ok`. Dazu ein deutscher Begründungstext.
  - `limits`: die verwendeten Warngrenzen und die Abweichungsschwelle, damit das Dashboard sie anzeigt.

Das Backend serviert selbst unter `/api/v1/...`; Nginx reicht `/api/` unverändert durch. Docker-Healthcheck auf `/api/v1/health`. OpenAPI-Doku unter `/api/docs`.

Details:
- Listen mit `limit`/`offset` (Obergrenze `API_MAX_LIMIT`, Default 5000) und `total`.
- Zeitstempel als ISO-8601 mit Zeitzone; naive Zeitstempel in Parametern → 422.
- Unbekannte Turbine/Event → 404.
- `/turbines` liefert je Turbine: Ampel (B15), aktuelle Abweichung (letzter bewertbarer Bin), offenes Event (inkl. `reopen_count`) und `backfill_running`.
  - Grau = letzter Messwert (Event-Time) älter als `STATUS_STALE_MIN` gegen die Wanduhr. Während des Backfills ist grau daher erwartet.
  - `backfill_running` = Daten treffen ein, ihre Event-Time liegt aber mehr als `BACKFILL_LAG_S` zurück.
- `/power-curve` liefert die Referenzkurve und die neuesten Bins des Zeitraums (Default 2000) mit `is_valid`, `filter_reason`, `deviation_pct` und `expected_power_kw`; `truncated` zeigt eine Kürzung an.
- `/pipeline/status` antwortet auch ohne RabbitMQ-Management mit Teilergebnis (`broker_available=false`) statt mit 500.

---

## 7. Simulator

Konfigurierbar per `.env`, **deterministisch** per Seed (`SIM_SEED`, reproduzierbar für Demo und Tests). Der Simulator kennt die festen Turbinen-UUIDs aus dem Seed.

**Zeitmodell:**
- Beim Start erzeugt er einen **historischen Backfill** über `SIM_BACKFILL_DAYS` (Default **8 Tage**) bis „jetzt". Der Start wird auf das 10-Min-Bin-Raster abgerundet (`SIM_BACKFILL_ALIGN_S`), damit der erste Bin vollständig ist. Die Daten laufen schnell als Batch über denselben Pfad (RabbitMQ, gleicher Validator).
- `SIM_TIME_FACTOR` (Zeitraffer) gilt **nur für den Backfill**. Danach läuft der Simulator in **Echtzeit** weiter.
- `SIM_SAMPLE_INTERVAL_S` = 10 s (simulierte Zeit).
- „Tag n" bezeichnet den n-ten 24-h-Abschnitt ab Backfill-Start (Tag 1 = erste 24 h).

**Physik:**
- Windmodell korreliert, mit Tagesgang. Leistung = Soll-Kennlinie + Rauschen.
- Yaw-Verlust nach dem physikalischen **cos³-Modell**: P = P_soll · cos³(yaw_error). Das ist eine dokumentierte Demo-Annahme.
- **Sturm-Hysterese:** Ab Wind > 25 m/s Status `STOPPED` und 0 kW. Wiederanlauf erst, wenn der Wind unter `SIM_RESTART_WIND_MS` (Default 20 m/s) fällt; bis dahin bleibt der Status `STOPPED` mit 0 kW.

**Szenarien je Turbine** (`SIM_TURBINE_COUNT`, Default **4**):

| Turbine | Szenario |
|---|---|
| T1 | gesund |
| T2 | systematischer Yaw-Error **20°** ab Tag 6 (cos³(20°) ≈ 0,83 → ~17 % Verlust, Severity `low`) |
| T3 | schleichende Verschmutzung: Leistung sinkt linear über die 8 Backfill-Tage bis ~15 %, danach konstant |
| T4 | Pitch-Fehlstellung ab Tag 7: Pitch +8°, Leistung × (1 − 2,5 %/° × 8°) = **−20 %** bei jeder Windgeschwindigkeit (Demo-Annahme, `SIM_PITCH_LOSS_PCT_PER_DEG`) |
| T5+ | gesund (Seed und Simulator erzeugen T5 … Tn als Kopie von T1 mit IDs `00000000-0000-4000-8000-<n>`) |
| per API angelegt (M9) | gesund, mit eigener Kennlinie, Cut-in/Cut-out und Nennleistung |

**Per API angelegte Turbinen (M9):**
- Der Simulator fragt alle `SIM_TURBINE_REFRESH_S` (Default 60 s) `GET {SIM_API_URL}/turbines` ab und lädt unbekannte Turbinen über `GET /turbines/{id}`.
- Beim Start übernimmt er alle schon vorhandenen Turbinen sofort, sie bekommen also auch den Backfill. Später angelegte Turbinen übernimmt er erst, wenn er sie in **zwei aufeinanderfolgenden Abfragen** gesehen hat. Mit `SIM_TURBINE_REFRESH_S ≥ REGISTRY_REFRESH_S` kennt die Ingestion die Turbine dann schon, und die ersten Messwerte landen nicht in der DLQ.
- Turbinen mit Seed-ID (`00000000-0000-4000-8000-…`) übernimmt er nie aus der API; für sie gilt weiter `SIM_TURBINE_COUNT`. Neue Turbinen sind gesund, die Szenarien bleiben an T2–T4 gebunden.
- Danach liefert er für sie Echtzeit-Daten (kein nachträglicher Backfill). Bis der erste 10-Min-Bin geschlossen und analysiert ist, zeigt das Dashboard „Keine Daten“.
- Ist das Backend nicht erreichbar, arbeitet der Simulator mit den bekannten Turbinen weiter und versucht es beim nächsten Intervall erneut.
- Der Windverlauf neu übernommener Turbinen nutzt denselben Park-Wind; die Zufallsfolge der Seed-Turbinen verschiebt sich dadurch ab diesem Zeitpunkt (Determinismus gilt für einen Lauf ohne Laufzeit-Änderungen).

**Zusätzliche Größen (M10, Demo-Annahmen, eigener Zufallsstrom `SIM_SEED + 3`, damit Wind, Leistung und Szenarien unverändert bleiben):**
- Windrichtung: parkweiter, korrelierter Verlauf um `SIM_WIND_DIRECTION_MEAN_DEG` (Default 240°, Südwest) mit Streuung `SIM_WIND_DIRECTION_STD_DEG` (30°) und derselben Korrelationszeit wie der Wind, je Turbine ± `SIM_WIND_DIRECTION_TURBINE_STD_DEG` (3°).
- Rotordrehzahl: 0 bei `STOPPED`; unter Cut-in Trudeln bis `SIM_ROTOR_MIN_RPM` (6) × Wind / Cut-in; darüber `SIM_ROTOR_RATED_RPM` (16) × Wind / Nennwind, begrenzt auf [`SIM_ROTOR_MIN_RPM`, `SIM_ROTOR_RATED_RPM`]; Rauschen `SIM_ROTOR_NOISE_STD_RPM` (0,2).
- Außentemperatur: `SIM_AMBIENT_TEMP_MEAN_C` (10 °C) mit Tagesgang ± `SIM_AMBIENT_TEMP_DIURNAL_C` (4 °C), Maximum `SIM_AMBIENT_TEMP_PEAK_HOUR_UTC` (14 Uhr UTC), Rauschen `SIM_AMBIENT_TEMP_NOISE_STD_C` (0,3 °C), für alle Turbinen gleich.

**Betriebsereignisse und Komponenten-Temperaturen (M11, Demo-Annahmen, eigene Zufallsströme `SIM_SEED + 4` für Ereignisse und `SIM_SEED + 5` für Temperaturen):**
- Geplante Wartung: jede Seed-Turbine einmal, Turbine *i* (0-basiert) an Tag `SIM_MAINTENANCE_FIRST_DAY` (2) + *i* ab `SIM_MAINTENANCE_START_HOUR_UTC` (8) für `SIM_MAINTENANCE_DURATION_H` (4 h): `MAINTENANCE`, 0 kW, Rotor 0. `0` h schaltet sie ab.
- Störungen: auf allen Turbinen im Mittel `SIM_FAULTS_PER_DAY` (0,3) pro Tag, Dauer gleichverteilt zwischen `SIM_FAULT_MIN_MIN` (30) und `SIM_FAULT_MAX_MIN` (120) Minuten: `FAULT`, 0 kW, Rotor 0. Wartung hat Vorrang vor Störung, beide vor dem Sturm-Stopp. Wind und Szenarien bleiben unverändert; die Bins werden über den Statusfilter nicht bewertet.
- Hauptlager: Außentemperatur + `SIM_BEARING_TEMP_RISE_C` (12) + `SIM_BEARING_TEMP_LOAD_RISE_C` (18) × Auslastung; Getriebeöl: Außentemperatur + `SIM_GEARBOX_OIL_TEMP_RISE_C` (25) + `SIM_GEARBOX_OIL_TEMP_LOAD_RISE_C` (25) × Auslastung. Beide folgen dem Ziel träge (Zeitkonstante `SIM_COMPONENT_TEMP_TAU_MIN`, 30 min) mit Rauschen `SIM_COMPONENT_TEMP_NOISE_STD_C` (0,3 °C).
- Szenario T1: Getriebeöl steigt linear über `SIM_T1_GEARBOX_RAMP_DAYS` (8) Tage um bis zu `SIM_T1_GEARBOX_OIL_EXTRA_C` (12 °C) – überschreitet bei hoher Last die Warngrenze, ohne die Leistung zu ändern (keine Underperformance).

**Ereignisse (alle Parameter per `.env`):**
- Sturmphase an Tag 5 ab Stunde 12 (ab Tagesbeginn), Dauer 3 h, Wind 28 m/s (> 25 m/s, 0 kW, siehe Hysterese) → darf **keinen** Alarm auslösen
- Böen: 3-Minuten-Leistungseinbrüche um 15 % (`SIM_GUST_DROP_PCT`, Akzeptanzfall „15 % für < 5 Min“ aus §5.2) auf allen Turbinen, im Mittel 4 pro Tag (Zufallsstrom mit eigenem Seed) → dürfen **keinen** Alarm auslösen. 30 % bleibt als Stresstest: auch dann kein Alarm bei gesunden Turbinen (größtes Fenster-Mittel 9,23 %, 2,77 Prozentpunkte unter der Schwelle)
- `SIM_MALFORMED_RATE` (Default 2 %): fehlerhafte Nachrichten (negativer Wind, fehlender Timestamp, unbekannte Turbine) → landen in der DLQ

---

## 8. Dashboard (Next.js, nur über das Gateway unter `/`)

Greift **nur über die API** `/api/v1` zu, nicht auf die Datenbank. Einzige Schreibfunktion ist das Anlegen von Turbinen (M9). Der Container bekommt keine Datenbank-Variablen, und das Projekt enthält keine Datenbank-Pakete. Der Browser ruft die API relativ über denselben Origin (Gateway) auf; CORS ist nicht nötig.

- **Aktualisierung:** alle `DASHBOARD_REFRESH_S` (Default 15 s) per SWR. Unveränderte Antworten zeichnen nichts neu.
- **Laufzeit-Einstellungen:** `DASHBOARD_REFRESH_S`, `DASHBOARD_API_TIMEOUT_S`, `DASHBOARD_REPORT_TIMEOUT_S`, `DEVIATION_THRESHOLD_PCT`, `SEVERITY_MEDIUM_PCT`, `SEVERITY_HIGH_PCT`, `PARK_DAILY_MAX_DAYS`, `INSIGHTS_MAX_DAYS` sowie der Demo-Zugang `DASHBOARD_LOGIN_USER`, `DASHBOARD_LOGIN_PASSWORD`, `DASHBOARD_SESSION_SECRET` (M14) kommen aus der Container-Umgebung, nicht aus `NEXT_PUBLIC_*`. Eine Änderung braucht einen Neustart, keinen Neubau.
- **Zustände:** Jede Seite und Kachel hat einen Lade-, Leer- und Fehlerzustand. Ist die API nicht erreichbar oder zu langsam, erscheint eine deutsche Fehlermeldung mit „Erneut versuchen“; die Seite stürzt nicht ab und erholt sich ohne Neuladen.
- **Darstellung:** dunkles Leitstand-Design als Standard, helles Design umschaltbar (im Browser gespeichert). Ampelfarben nie allein, immer mit Text oder Symbol. WCAG-AA-Kontrast, per Tastatur bedienbar, ARIA-Beschriftungen für Tabellen, Gauges und Diagramme. Ab 360 px Breite nutzbar.
- **Formate:** deutsche Zahlen, 24-h-Zeit in Browser-Ortszeit, UTC im Tooltip.
- **Adressen:** stabile URL je Seite und je Event (`/events/{id}`); Filter und Auswahl stehen in der URL.
- **Nur echte API-Daten:** keine Wetterdaten, keine Karten mit erfundenen Koordinaten, keine Steuerelemente für die Anlagen.

Seiten:

0. **Startseite (`/`, M14, öffentlich):** Landing Page mit Kurzbeschreibung, Park live (je Turbine ein animiertes Windrad mit Status und Abweichung aus der API), Datenfluss, Kennlinien-Skizze (schematisch, ohne Messwerte), den vier Diagnose-Ursachen, den Funktionsseiten und einem Abschluss mit Aufruf. Animationen stehen bei „reduzierter Bewegung“ still. Zwei Karten zeigen den Park live aus der offenen API (Anteil Turbinen „Normal“, aktuelle Abweichung je Turbine mit Schwelle `DEVIATION_THRESHOLD_PCT`), keine erfundenen Werte. „Anmelden“ / „Jetzt starten“ führen zu `/anmelden`, angemeldet direkt zur Übersicht.
   **Anmeldung (`/anmelden`, M14):** ein gemeinsamer Demo-Zugang für alle aus `DASHBOARD_LOGIN_USER` / `DASHBOARD_LOGIN_PASSWORD` (Vorgabe `admin` / `admin`). Prüfung serverseitig; danach ein HttpOnly-Cookie (Benutzername + HMAC mit `DASHBOARD_SESSION_SECRET`, leer = zufällig je Start) bis zum Schließen des Browsers. Ohne gültiges Cookie leiten alle Dashboard-Seiten auf `/anmelden?next=<Seite>` um und kehren nach der Anmeldung dorthin zurück (nur Pfade dieser Seite). „Abmelden“ in der Kopfzeile löscht das Cookie. **Nur eine Sperre der Oberfläche:** die API unter `/api/` bleibt offen.
1. **Übersicht (`/uebersicht`; bis M13 unter `/`):** Satz „x von y Turbinen brauchen Aufmerksamkeit“, Liste der auffälligen Turbinen (M13b), interaktive Parkkarte (M12), Tabelle aller Turbinen und Hinweis „Backfill läuft“. Ampel:
   - grün = kein offenes Event
   - gelb = offenes Event `low`
   - rot = offenes Event `medium` oder `high`
   - grau = seit 30 Min (`DASHBOARD_STALE_MIN`) keine Daten
2. **Power Curve (`/power-curve`):** Turbine und Zeitraum wählbar. Ist-Punkte gegen die Soll-Kennlinie mit gestrichelter Toleranzgrenze (Soll − `DEVIATION_THRESHOLD_PCT`) und schattiertem Korridor dazwischen. Bewertete Punkte innerhalb der Toleranz in der Akzentfarbe, Punkte unter der Toleranz rot, gefilterte Bins als graue Ringe mit Grund im Tooltip (Tooltip zeigt Ist, Soll und Abweichung). Legende über dem Diagramm mit Anzahl je Gruppe. Daneben Kennzahlen: Bins gesamt mit Anteil bewertet, Anteil unter Toleranz, mittlere Abweichung, Filtergründe nach Häufigkeit. Achsen mit deutschem Zahlenformat (gilt für alle Diagramme).
3. **Events & Diagnose (`/events`, `/events/{id}`):** Tabelle mit Filtern (Turbine, Schwere, Status). Detail mit Status, Schwere, maximaler Abweichung und Ende; wahrscheinliche Ursachen mit Konfidenz, Messwerte, „Was bedeutet das?“, „Empfohlene Prüfung“ und dem Hinweis, wie oft das Event kurz unterbrochen wurde.
4. **Pipeline (`/pipeline`):** Datenfluss Simulator → RabbitMQ → Ingestion → Aggregation → Analyse mit Status je Stufe, soweit die API ihn liefert; Queue-Tiefe, DLQ-Anzahl, letzter Empfang und letzter Bin je Turbine. Teilergebnisse der API werden angezeigt.
   **Parkkarte (M12):** Leaflet-Karte mit Zoom (Mausrad, Buttons, Touch) und Verschieben. Grundkarte umschaltbar: **Satellit** (Esri World Imagery, Standard) und **Karte** (OpenStreetMap), jeweils mit Quellenangabe; Maßstabsleiste. Turbinen erscheinen an ihren Koordinaten als Marker mit Name, Ampelfarbe und Status-Kurztext (nicht nur Farbe); Klick öffnet die Turbinen-Details wie bisher, das Popup verlinkt Cockpit und Messwerte. Der Kartenausschnitt passt sich beim Laden an alle Turbinen an (Button „Alle Turbinen“ stellt das wieder her). Die Kacheln lädt der Browser direkt vom Kartendienst (Internetzugang nötig); ohne Kacheln bleibt die Karte mit Markern bedienbar. Turbinen ohne Koordinaten stehen in einer Liste unter der Karte.
5. **Turbinen (`/turbines`, M9):** Tabelle aller Turbinen (Name, Standort, Nennleistung, Ampel) und Formular „Turbine hinzufügen“. Die Kennlinie wird als CSV (`wind_speed_ms,power_kw`) eingegeben und ist mit der Kennlinie einer bestehenden Turbine vorbelegt (Vorlage wählbar). Fehler der API (422, 409) erscheinen als deutsche Meldung am Formular; nach Erfolg erscheint die Turbine ohne Neuladen in der Tabelle und in der Übersicht mit dem Hinweis, dass Daten erst nach dem nächsten Simulator-Abgleich und dem ersten 10-Min-Bin eintreffen.
6. **Messwerte (`/measurements`, M10):** Turbine und Zeitraum (24 h, 3 Tage, 8 Tage) in der URL. Zeitreihen der 10-Min-Bins mit gemeinsamer Zeitachse und Zoom: Wind und Leistung, Abweichung mit Schwelle `DEVIATION_THRESHOLD_PCT`, Pitch und Rotordrehzahl, Gierfehler, Generator- und Außentemperatur. Gefilterte Bins grau markiert. Dazu eine **Windrose** (12 Sektoren à 30°, Windklassen 0–4, 4–8, 8–12, 12–16, > 16 m/s, Anteil der Bins in %) und eine Tabelle der Kennwerte (Min, Mittel, Max je Größe).
8. **Anlagen-Cockpit (`/cockpit`, M11):** Turbine und Zeitraum (3, 8, 14, 31 Tage) in der URL, Daten aus `/turbines/{id}/insights`. Kacheln: Leistungs-Tacho (aktuelle Leistung gegen Nennleistung, Wind, Rotordrehzahl, Energie im Zeitraum), aktuelle Temperaturen je Komponente gegen ihre Warngrenze, Komponenten-Schema der Gondel mit Zustand (Farbe **und** Icon/Text), Unterleistungs-Stunden je Tag, Energieverluste nach Ursache (Pareto), Zeitanteile nach IEC 61400-26 (Ring mit Verfügbarkeit in der Mitte), Temperaturverläufe (Tagesmittel mit Warngrenzen) und Heatmap Stunde × Tag des Unterleistungs-Anteils. Jede Grafik hat eine Tabellenansicht oder eine Tabelle daneben.
7. **Park-Vergleich (`/park`, M10):** Daten aus `/park/daily`. Kennzahlen des Zeitraums (Energie, Verfügbarkeit, Ertragsverlust), Balken Ist- gegen Soll-Energie je Turbine, Verfügbarkeit je Turbine, **Heatmap** mittlere Abweichung je Turbine und UTC-Tag (leere Zellen = nicht bewertbar), Linien Tagesenergie je Turbine.
9. **Berichte & Export (`/reports`, M13):** Betriebsbericht für einen Zeitraum, im Browser aus denselben API-Daten zusammengestellt (kein neuer Endpunkt).
   - **Konfigurator:** Zeitraum (letzte 7 Tage, laufender Monat, letzter Monat, letztes Quartal, benutzerdefiniert, jeweils ganze UTC-Tage), Turbinen (alle oder Auswahl), Module: KPI-Zusammenfassung, Zeitanteile und Verfügbarkeit nach IEC 61400-26, Energieverluste und Abweichungen, Diagnose-Events (die 10 mit der größten Abweichung), Leistungskennlinien (Bin-Methode über die bewerteten Bins in Windklassen von 1 m/s, Mittel von Ist und Soll, kleines Diagramm).
   - Die API begrenzt `/park/daily` und `/insights` auf `PARK_DAILY_MAX_DAYS` bzw. `INSIGHTS_MAX_DAYS`. Längere Zeiträume fragt der Bericht in Abschnitten ab und summiert Stunden und kWh; Prozentwerte werden aus den Summen neu berechnet.
   - **Vorschau:** A4-Seite im hellen Design mit Kopf (Park, Zeitraum, Erstellzeit, Hinweis „simulierte Daten“), Kennzahlen, kompakten Tabellen und einem Feld für Prüfvermerke (geprüft von, Datum, Unterschrift, Bemerkungen).
   - **Aktionen:** „Als PDF speichern“ öffnet den Druckdialog des Browsers mit einem Druck-Stylesheet nur für den Bericht. „Komplettpaket als ZIP“ enthält den Bericht als druckfertige HTML-Datei und je Modul eine CSV-Datei. Ein PDF erzeugt nur der Browser beim Drucken; das Dashboard bringt keinen PDF-Generator mit.
   - Die Zeitanteile folgen den Kategorien von IEC 61400-26-1, soweit die SCADA-Daten sie hergeben (§6). Der Bericht nennt das so und behauptet keine Normkonformität.

**Exporte (M13):** Jede Fachseite hat oben rechts in der Kopfleiste ein Menü „Exportieren“. Exportiert wird immer genau die aktuelle Auswahl (Turbine, Zeitraum, Filter).

| Seite | Formate |
|---|---|
| Messwerte | CSV der 10-Min-Bins; JSON der 10-Min-Bins inkl. Statusflag und Filtergrund; Windrose als PNG oder SVG |
| Power Curve | CSV der Kennlinien-Auswertung (Ist, Soll, Abweichung, bewertet, Filtergrund, unter Toleranz); Diagramm als PNG |
| Park-Vergleich | Excel (`.xlsx`, Blätter „Turbinen“ und „Tageswerte“) und CSV der Vergleichstabelle |
| Events & Diagnose | CSV der gefilterten Events mit Hauptursache; Wartungsprotokoll über den Druckdialog (PDF) |

- **CSV:** UTF-8 mit BOM, Trennzeichen Semikolon, Dezimalkomma; Zeitstempel ISO 8601 in UTC. So öffnet Excel mit deutschen Ländereinstellungen die Datei direkt.
- **Dateinamen:** `windmon_<inhalt>_<turbine>_<von>_<bis>.<endung>`, Datumsangaben als UTC-Tage.
- Die API liefert nur 10-Min-Bins, keine Rohwerte; Parquet wird nicht angeboten (dafür wäre eine große WebAssembly-Bibliothek nötig, JSON enthält dieselben Felder).
- Excel- und ZIP-Dateien entstehen im Browser mit `fflate` (einzige neue Abhängigkeit).

**Layout (M13):** Der Inhaltsbereich nutzt die volle Breite (kein `max-width`). Filter, Zeitraum und Export stehen in einer kompakten, beim Scrollen haftenden Kopfleiste je Seite. Flächen in drei Stufen (Hintergrund, Kachel, erhöht) mit haarfeinen Trennlinien; Zahlen mit festen Ziffernbreiten, Einheiten kleiner und gedämpft. Ampel-Kurztexte einheitlich: **Normal** (neutral), **Warnung** (gelb), **Kritisch** (rot), **Offline** (neutral mit Symbol, seit `DASHBOARD_STALE_MIN` keine Daten).

**Gestaltungssystem (M13b):**
- **Farbe nur für Abweichungen:** Gelb und Rot markieren Warnung und Kritisch. „Normal“ ist neutraler Text, „Offline“ neutral mit Symbol. Geschlossene Events zeigen ihre Schwere ohne Farbe. In Diagrammen tritt der Normalfall (z. B. Zeitanteil „Volle Leistung“) als ruhiges Grau zurück.
- **Eine Hauptfrage je Seite:** Die Übersicht beantwortet „Welche Turbine braucht jetzt Aufmerksamkeit?“ als Satz mit der Liste der auffälligen Turbinen, dringendste zuerst (Kritisch, Warnung, Offline; innerhalb gleich größere Abweichung zuerst). Karte und Tabelle aller Turbinen folgen darunter. Keine Erklärtexte unter den Seitentiteln.
- **Feste Maße:** 5 Schriftgrößen (11/12/13/16/24 px), 2 Schriftstärken (400/600), Abstände in 4er- und 8er-Schritten, 3 Diagrammhöhen (240/320/480 px). Tokens in `globals.css`.
- **Diagramme:** keine Achsen-Ticks, gestricheltes Raster, ein Tooltip-Stil. Linien mit höchstens 4 Reihen sind am Linienende beschriftet statt mit Legende.
- **Datenstand:** Die Kopfzeile zeigt das Alter des neuesten Messwerts („vor 3 min“, unter einer Minute „vor < 1 min“), die genaue Zeit als Tooltip.

---

## 9. Konfiguration

Alles über `.env` (mit kommentierter `.env.example`, keine Secrets im Repo): DB- und Broker-Zugang, Queue-Namen, alle Schwellwerte aus Abschnitt 5, Simulator-Parameter inkl. Szenarien und Ereignissen aus Abschnitt 7, Log-Level, Aufbewahrungsdauer. Variablen werden in `.env.example` ergänzt, sobald der Code sie nutzt.

**Betrieb auf einem Server (Demo, `deploy/`):** derselbe Compose-Stack auf einem einzelnen Server (z. B. AWS Lightsail, 4 GB RAM), ergänzt um `deploy/docker-compose.prod.yml`. Davor terminiert Caddy HTTPS mit automatischem Zertifikat für `WINDMON_DOMAIN` (ohne eigene Domain `<IP>.sslip.io`). Von außen offen sind nur 80 und 443; Gateway und RabbitMQ-Verwaltung hören nur auf `127.0.0.1`. Hinter HTTPS setzt das Dashboard das Anmelde-Cookie mit `Secure`. `deploy/make-env.sh` erzeugt die `.env` mit neuen Passwörtern. Anleitung: `deploy/README.md`.

---

## 10. Tests und Qualität

**pytest, Domänenlogik ohne Datenbank:**

- **Validierung:** gültig · `wind_speed_ms < 0` · fehlender `timestamp` · naive Zeitzone · unbekannter `status_flag` · `NaN` · unbekannte Turbine · < 200 ms
- **Preprocessing:** 0 kW bei Wind > 25 m/s wird gefiltert · Schwachwind gefiltert · `FAULT` gefiltert · korrekte 10-Min-Mittelwerte · zu wenige Samples → Bin ungültig mit `filter_reason` · Watermark: Bin erst nach Sample im Folge-Bin abgeschlossen
- **Power-Curve-Analyzer:** Interpolation korrekt · oberhalb Nennwind konstant · 11 % → kein Event · 13 % im Fenster → Event · 15 % nur < 5 Min (Böe) → **kein** Event · Severity-Grenzen (inkl. 20 % → medium) · gefilterter Bin löst nie aus · Schließen unter 10 % · Fenster-Reset bei Lücke > 3 Bins
- **Diagnose:** Yaw 9° systematisch → Ursache „Fehlausrichtung der Gondel" mit Indikatortext · Yaw 7° → keine R1 · hohe Streuung → keine R1 · < 3 Bins → R1 nicht bewertbar · R4 mit < 7 Tagen → nicht bewertbar · Fallback-Fall

**Integration (gegen Postgres):** Migration auf `head` und zurück, DB-Constraints (Unique, Foreign Keys, Checks, ein offenes Event pro Turbine), Seed idempotent.

**Smoke-Test:** `scripts/smoke_test.sh` startet den Stack, wartet auf Healthchecks und prüft per API:
- (a) Telemetrie kommt an
- (b) die DLQ wird gefüllt
- (c) für T2 entsteht ein Yaw-Event mit Diagnose
- (d) der Sturm erzeugt **kein** Event

**Qualität:** `ruff` und `mypy` ohne Fehler; Coverage ≥ 80 % für `preprocessing`, `analysis`, `diagnostics`, `schemas`; GitHub-Actions-Workflow für Lint + Tests.

---

## 11. Abnahmekriterien (Definition of Done)

- `cp .env.example .env && docker compose up --build` startet alles fehlerfrei, alle Healthchecks grün
- Dashboard unter `http://localhost:8080` erreichbar, RabbitMQ-UI unter 15672
- Nach ≤ 5 Minuten ab Simulator-Start (inklusive Backfill) sichtbar:
  - Yaw-Event für T2 mit erklärender Diagnose
  - Verschmutzungs-Verdacht für T3
  - Pitch-Diagnose für T4
  - **kein** Alarm für T1 und für Sturm/Böen
- Fehlerhafte Nachrichten erscheinen in der DLQ und im Pipeline-Status
- `pytest`, `ruff`, `mypy` laufen grün
- README (deutsch): Start, Architekturüberblick, Konfiguration, Tests, Troubleshooting

---

## 12. Meilensteine

| # | Inhalt | Prüfung |
|---|---|---|
| M0 | Repo-Gerüst, `docker-compose` mit Postgres + RabbitMQ + Healthchecks, `.env.example`, CI-Skelett | `docker compose up` grün |
| M1 | Datenmodell, Alembic-Migration, Seed (4 Turbinen, Kennlinie), `migrate`-Service | Migration läuft, Seed vorhanden, zweiter Lauf ändert nichts, Constraint-Tests grün |
| M2 | Pydantic-Validierung + Tests (TDD) | Tests grün |
| M3 | Ingestion: Publisher, Consumer, DLQ, `POST /ingest`, Simulator (Basis inkl. Backfill) | Nachrichten in `raw_telemetry`, Fehler in DLQ |
| M4 | Preprocessing/Schutzfilter + Celery Beat/Worker + Tests | Bins in `telemetry_data`, Sturm gefiltert |
| M5 | Power-Curve-Analyzer + Events + Tests | Böe: kein Event, Defekt: Event |
| M6 | Diagnostic Engine + Tests, Simulator-Szenarien vollständig (T4 zuletzt) | Yaw-Event mit Indikatortext |
| M7 | Backend-API, Dashboard, Nginx-Gateway | Alle Dashboard-Seiten funktionieren |
| M7b | Dashboard von Streamlit auf Next.js umgestellt (Begründung in `ARCHITEKTUR.md`), Backend unverändert | Vier Seiten im Stack, Vitest und Playwright grün, Einstellungen zur Laufzeit belegt |
| M8 | Smoke-Test, README, CI, Aufräumen | Abschnitt 11 erfüllt |
| M9 | Turbinen zur Laufzeit anlegen: `POST/GET /turbines`, Seite `/turbines`, Simulator übernimmt neue Turbinen | Turbine im Dashboard angelegt, nach Abgleich Messwerte und Bins im Stack, keine DLQ-Einträge für sie |
| M12 | Turbinen-Koordinaten (Modell, Seed, API, Formular) und interaktive Satellitenkarte in der Übersicht | Turbinen an ihren Koordinaten auf der Karte, Zoom und Kartenwechsel funktionieren, alle Prüfungen grün |
| M11 | Komponenten-Temperaturen, Wartung und Störungen im Simulator, `/turbines/{id}/insights`, Seite `/cockpit` | Cockpit zeigt je Turbine Tacho, Temperaturen, Komponenten, Verluste, IEC-Zeitanteile und Heatmap; Szenarien und Events unverändert, alle Prüfungen grün |
| M13 | Layout über die volle Breite mit haftender Kopfleiste, Exporte je Fachseite (CSV, JSON, XLSX, PNG/SVG, Druck), Seite `/reports` mit Berichtsvorschau, Druck und ZIP | Exporte enthalten die aktuelle Auswahl, Bericht druckbar, alle Prüfungen grün |
| M13b | Gestaltungssystem (Schrift, Abstände, Diagrammhöhen), Farbe nur für Abweichungen, Übersicht nach Dringlichkeit | Übersicht beantwortet „Wer braucht Aufmerksamkeit?“, alle Prüfungen grün |
| M14 | Landing Page unter `/`, Übersicht unter `/uebersicht`, Demo-Anmeldung vor dem Dashboard | Ohne Anmeldung keine Dashboard-Seite, nach Anmeldung zurück zur angeforderten Seite, alle Prüfungen grün |
| M10 | Neue SCADA-Größen (Windrichtung, Rotordrehzahl, Außentemperatur) in Validierung, Datenmodell, Aggregation, Simulator und API; `/park/daily`; Seiten `/measurements` und `/park` | Neue Größen in Bins und Diagrammen, Szenarien und Events unverändert, alle Prüfungen grün |

---

## 13. Bekannte Einschränkungen

- **Windabhängige Verzerrung der Abweichung (Folge von C1):** P_soll wird aus dem *mittleren* Bin-Wind interpoliert, die Ist-Leistung ist aber der Mittelwert der Leistungen bei schwankendem Wind (Jensen-Ungleichung).
  - Im konvexen Kennlinienbereich (4–8 m/s) liegt die Ist-Leistung systematisch *über* dem Soll.
  - Im konkaven Knick vor Nennwind (9–12 m/s) liegt sie leicht *darunter*.
  - Gemessen in M5 an 4 gesunden Turbinen über 8 Tage (3.851 bewertbare Bins):
    - Mittel −0,73 %, Standardabweichung 1,51 %
    - bei 4 m/s im Mittel −2,6 % (Minimum −18,7 %)
    - bei 9–12 m/s im Mittel +0,2 bis +0,7 % (Maximum +3,7 %)
    - größtes Fenster-Mittel +2,34 %
  - Fehlalarme entstehen dadurch nicht. Echte Verluste knapp über der Schwelle (z. B. 15 % Verschmutzung) können bei schwachem Wind aber unter die Close-Schwelle rutschen; das Event schließt dann und öffnet erneut (Flattern).
- **Böen plus moderater Verlust:** Eine Böe (30 % × 3 min) senkt einen 10-Min-Bin um bis zu 9 %. Zusammen mit einer moderaten Unterleistung kann das Fenster-Mittel (2 Bins) kurz über 12 % steigen.
  - Bei gesunden Turbinen bleibt es darunter: größtes Fenster-Mittel mit Böe 9,23 % (M6).
  - Seit M6b ist der Simulator-Default 15 %, damit verschwindet der Böen-Anteil am Flattern.
- **Flattern bei Verlusten nahe der Schwelle (offen):** Eine Abweichung, die langsam durch 12 % wandert (T3: ~1,9 %/Tag) oder nur wenige Prozentpunkte darüber liegt (T3 ~15 %, T2 ~17 %), schwankt mit Wind und Böen um die Schließschwelle. Das Event schließt dann und öffnet erneut.
  - Offline über 6 Startzeiten gemessen (M6b): Weder `CLOSE_THRESHOLD_PCT` 9/8/7 noch Fenster 3, `MIN_EXPECTED_POWER_PCT=10` oder ein Endverlust von 20 % liefern robust genau ein Event je Fehlerturbine.
  - Gelöst in M6c durch die Zusammenführungsregel (§5.2): Bei allen 6 gemessenen Startzeiten entsteht je Fehlerturbine genau ein Event; die Unterbrechungen sind über `reopen_count` sichtbar.
- **Zwei Störungen innerhalb von 24 h verschmelzen:** Beginnt ein neuer, eigenständiger Fehler weniger als `EVENT_MERGE_GAP_HOURS` nach dem Ende eines Events derselben Turbine, wird er als Fortsetzung des alten Events geführt (`start_time` des alten Events, `reopen_count` > 0). Die Diagnose läuft nach dem Wiederöffnen neu und zeigt die aktuelle Ursache.
- **Laufzeit:** Die 5 Minuten aus §11 sind ein Richtwert und hängen von den Docker-Ressourcen ab (gemessen 185–299 s bei 4 CPUs / 3,8 GB, langsamer bei ausgelasteter VM). Empfohlen: 4 CPUs und 6 GB RAM für Docker.
- **Turbinen anlegen ohne Anmeldung (M9):** `POST /api/v1/turbines` ist wie die übrige API nicht geschützt. Das ist für die lokale Demo hinter dem Gateway gedacht; vor einem Betrieb im Netz braucht die API eine Authentifizierung.
- **Keine Bearbeitung, kein Löschen (M9):** Angelegte Turbinen lassen sich über die API weder ändern noch löschen. Ein Tippfehler im Namen oder in der Kennlinie wird über die Datenbank (`docker compose exec postgres psql …`) korrigiert, solange noch keine Messdaten an der Turbine hängen.
