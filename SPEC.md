# WindMon – MVP-Spezifikation

> Zweck: Diese Datei ist der Auftrag an Claude Code. Sie am besten als `SPEC.md` im Repo-Root ablegen.
> Code, Bezeichner, Kommentare und Commit-Messages auf **Englisch**; UI-Texte, Diagnose-Texte und README auf **Deutsch**.

---

## 0. Arbeitsweise (bitte zuerst lesen)

1. **Nicht alles in einem Rutsch bauen.** Lies diese Spec vollständig und erstelle dann zuerst einen Plan (Plan Mode): Verzeichnisstruktur, Meilensteine, offene Fragen. Warte auf meine Freigabe.
2. Arbeite die Meilensteine aus Abschnitt 12 **nacheinander** ab. Nach jedem Meilenstein: Tests und Linter ausführen, `docker compose up --build` prüfen, committen.
3. Domänenlogik (Validierung, Filter, Power-Curve-Analyzer, Diagnose-Regeln) wird als **reine Funktionen ohne I/O** geschrieben und **test-first** entwickelt (TDD). Datenbank, RabbitMQ und FastAPI sind dünne Adapter darum herum.
4. Erfinde keine Fachwerte. Wo diese Spec einen Wert festlegt, gilt er. Wo etwas fehlt oder widersprüchlich ist, frage nach, statt zu raten. Alle Schwellwerte kommen aus der Konfiguration (`.env`), nicht aus dem Code.
5. Halte `CLAUDE.md` (Befehle, Konventionen, Architektur-Kurzfassung) und `PROGRESS.md` (erledigt / offen / Entscheidungen) aktuell.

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
                       │                                      │
   POST /ingest ───────┘ (gleicher Validator,                 ▼
   ungültig ──> DLQ       gleiche Queue)         Celery Beat (jede Minute)
                                                              │
                                   Aggregation + Schutzfilter (10-Min-Bins)
                                                              ▼
                                       telemetry_data ──> Power-Curve-Analyzer
                                                              │ Event?
                                                              ▼
                                                   Diagnostic Engine ──> diagnostic_log
Dashboard (Streamlit) ──HTTP──> Gateway (Nginx) ──> Backend-API ──> Postgres
```

### Services (docker-compose)

| Service | Image / Build | Aufgabe |
|---|---|---|
| `gateway` | nginx:1.27-alpine | Reverse Proxy, Port 8080 → 80. `/` → dashboard (inkl. WebSocket-Upgrade für Streamlit, `/_stcore/stream`), `/api/` → backend |
| `backend` | `./backend` | FastAPI-API (nur Lesen + `POST /ingest`) |
| `ingestion` | `./backend` (anderer Command) | AMQP-Consumer: validieren, persistieren, ack/nack |
| `worker` | `./backend` (Celery) | Aggregation, Analyse, Diagnose |
| `beat` | `./backend` (Celery Beat) | periodische Tasks |
| `simulator` | `./simulator` | SCADA-Simulator, publiziert nach RabbitMQ |
| `dashboard` | `./dashboard` | Streamlit, Port 8501 |
| `rabbitmq` | rabbitmq:3-management | Broker, Management-UI auf 15672 |
| `postgres` | postgres:16-alpine | Persistenz, Volume |

Alle Services mit **Healthchecks**; `depends_on` mit `condition: service_healthy`. Verbindungsaufbau zu RabbitMQ/Postgres mit Retry und Backoff.

### Stack

Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x (+ Alembic-Migrationen), aio-pika oder pika für AMQP, Celery (Broker: RabbitMQ), Streamlit + Plotly, pytest, ruff, mypy, GitHub Actions (Lint + Tests).

### Projektstruktur (Monorepo)

```
windmon/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI-Router
│   │   ├── core/           # Config (pydantic-settings), Logging
│   │   ├── schemas/        # Pydantic-Modelle (Eingang/Ausgang)
│   │   ├── models/         # SQLAlchemy-Modelle
│   │   ├── repositories/   # DB-Zugriff (Repository Layer)
│   │   ├── ingestion/      # Consumer, Publisher, DLQ-Handling
│   │   ├── preprocessing/  # Schutzfilter, 10-Min-Aggregation (pure)
│   │   ├── analysis/       # PowerCurveAnalyzer (pure)
│   │   ├── diagnostics/    # Regelkatalog (pure)
│   │   └── tasks/          # Celery-Tasks (dünne Adapter)
│   ├── alembic/
│   ├── tests/
│   ├── Dockerfile
│   └── pyproject.toml
├── simulator/
├── dashboard/
├── gateway/nginx.conf
├── db/seed/                # Stammdaten + Referenz-Leistungskurve
├── scripts/smoke_test.sh
├── .github/workflows/ci.yml
├── docker-compose.yml
├── .env.example            # alle Variablen dokumentiert; .env nicht committen
├── CLAUDE.md  PROGRESS.md  README.md
```

---

## 3. Datenmodell (PostgreSQL 16)

Alle Zeitstempel als `TIMESTAMPTZ` (UTC), **nicht** als String. Primärschlüssel UUID.

### Turbine
`id`, `name`, `location`, `cut_in_speed_ms` (Float, Default 3.0), `cut_out_speed_ms` (Float, Default 25.0), **neu:** `rated_power_kw` (Float).

### PowerCurvePoint (neu – Soll-Kennlinie)
`id`, `turbine_id` (FK), `wind_speed_ms`, `power_kw`. Die Soll-Leistung wird per **linearer Interpolation** zwischen den Stützpunkten berechnet; oberhalb Nennwind konstant `rated_power_kw`. Seed: generische ~2-MW-Kennlinie (Cut-in 3 m/s, Nennwind ≈ 12 m/s).

### RawTelemetry (neu – technische Zwischentabelle)
Die validierten Rohsamples, Eingabe für die Aggregation. Felder wie TelemetryData plus `received_at`. **Unique (turbine_id, timestamp)** für Idempotenz (`ON CONFLICT DO NOTHING`). Aufbewahrung konfigurierbar (Default 7 Tage, Cleanup-Task).

### TelemetryData (10-Minuten-Mittelwerte)
`id`, `turbine_id` (FK), `timestamp` (Beginn des Bins), `wind_speed_ms`, `active_power_kw`, `pitch_angle_deg`, `generator_temp_c`, `status_flag`, **neu:** `yaw_error_deg` (Float), `sample_count` (Int). Unique (turbine_id, timestamp).

> Hinweis: Die Anforderung „Yaw-Error > 8°" ist ohne Yaw-Messwert nicht umsetzbar – deshalb die neue Spalte `yaw_error_deg` (Abweichung Gondelrichtung zu Windrichtung).

### UnderperformanceEvent
`id`, `turbine_id` (FK), `start_time` (TIMESTAMPTZ), `deviation_pct` (Float), `severity` (`low` | `medium` | `high`), **neu:** `end_time` (nullable), `status` (`open` | `closed`).
Pro Turbine höchstens **ein offenes Event**; hält die Abweichung an, wird es fortgeschrieben (Dedupe), sonst geschlossen.

### DiagnosticLog
`id`, `event_id` (FK), `root_cause` (String, deutsch, z. B. „Fehlausrichtung der Gondel (Yaw-Error)"), `confidence_score` (Float 0–1), `indicator_details` (String, deutsch, **mit konkreten Messwerten und Schwellen**). Pro Event 1..n Einträge, absteigend nach Konfidenz sortiert.

---

## 4. Nachrichtenformat, Messaging, Validierung

**Payload (JSON):**
`turbine_id` (UUID), `timestamp` (ISO-8601, **mit Zeitzone**), `wind_speed_ms`, `active_power_kw`, `pitch_angle_deg`, `generator_temp_c`, `yaw_error_deg`, `status_flag`.

**Pydantic-Regeln (streng, `extra="forbid"`):**

| Feld | Regel |
|---|---|
| `wind_speed_ms` | 0 … 60 (negativ → ungültig) |
| `active_power_kw` | −50 … 1,2 × `rated_power_kw` |
| `pitch_angle_deg` | −5 … 95 |
| `generator_temp_c` | −40 … 200 |
| `yaw_error_deg` | −180 … 180 |
| `status_flag` | `OPERATING`, `STOPPED`, `MAINTENANCE`, `CURTAILED`, `FAULT` |
| `timestamp` | Pflicht, tz-aware, höchstens 5 Min in der Zukunft |
| `turbine_id` | muss in `Turbine` existieren, sonst ungültig |
| alle Floats | kein `NaN`/`Inf` |

**RabbitMQ:** Exchange `telemetry` → Queue `telemetry.raw` (durable) mit Dead-Letter-Exchange `telemetry.dlx` → Queue `telemetry.dlq`. Ungültige Nachrichten werden **mit Fehlergrund** (Header/Body) in die DLQ geleitet und als Error-Log protokolliert, **nicht** analysiert. Bei Erfolg ack. Nachrichten sind persistent.

**API-Pfad:** `POST /api/v1/ingest/telemetry` nutzt denselben Validator. Gültig → in dieselbe Queue publizieren (HTTP 202). Ungültig → HTTP 422 und ebenfalls in die DLQ.

**Abnahme:** Validierung einer Nachricht < 200 ms.

---

## 5. Fachliche Kernlogik

### 5.1 Preprocessing und Schutzfilter (läuft als Celery-Task, pure Funktionen)

Celery Beat startet jede Minute `aggregate_closed_bins`: Für jede Turbine werden alle **abgeschlossenen** 10-Minuten-Bins (Wanduhr-Raster :00, :10, :20 …) aus `raw_telemetry` aggregiert.

**Schutzfilter, pro Rohsample, vor dem Mitteln:**
- `wind_speed_ms > cut_out_speed_ms` → Sturm-Schutzabschaltung, ausfiltern (auch bei 0 kW)
- `wind_speed_ms < cut_in_speed_ms` → Schwachwind, ausfiltern
- `status_flag` ∈ {`STOPPED`, `MAINTENANCE`, `CURTAILED`} → ausfiltern

Ein Bin wird nur gespeichert, wenn mindestens `MIN_SAMPLES_PER_BIN_PCT` (Default 70 %) der erwarteten Samples übrig bleiben; sonst als „ungültig/gefiltert" markiert und **nicht** analysiert. Mittelwerte für alle Messgrößen, `status_flag` = häufigster Wert, `sample_count` mitspeichern. Gefilterte Bins dürfen **nie** ein Event auslösen.

### 5.2 Power-Curve-Analyzer

Pro neuem Bin: `P_soll = interpolate(PowerCurvePoint, wind_speed)`.

`deviation_pct = (P_soll − P_ist) / P_soll × 100`, nur berechnet wenn `P_soll ≥ MIN_EXPECTED_POWER_PCT` (Default 5 %) der Nennleistung.

**Glättung / Böenschutz:** gleitendes Fenster über die letzten `ANALYSIS_WINDOW_BINS` gültigen Bins (Default **2**, also ≥ 15–20 Min). Ein Event wird ausgelöst, wenn der **Fenster-Mittelwert der Abweichung > 12 %** (`DEVIATION_THRESHOLD_PCT`) liegt. Eine kurze Böe (z. B. 15 % Abweichung für < 5 Min) verschwindet im 10-Min-Mittel und im Fenster und löst **keinen** Alarm aus.

**Severity:** `low` 12–20 %, `medium` 20–35 %, `high` > 35 % (konfigurierbar).

**Ablauf:** Event anlegen bzw. offenes Event fortschreiben → Task `diagnose_event` anstoßen. Fällt der Fenster-Mittelwert unter die Schwelle, Event schließen. Erzeugung < 1 s nach Eintreffen des Bins.

### 5.3 Diagnostic Engine (regelbasiert, erklärbar)

Jede Regel ist eine eigene, einzeln testbare Funktion, die `(triggered, confidence, evidence)` liefert. Alle Schwellen aus der Konfiguration. Die Engine wertet über das Event-Fenster aus, nicht über einen Einzelwert. Das Diagnose-Fenster umfasst die letzten max(`ANALYSIS_WINDOW_BINS`, `DIAGNOSIS_MIN_BINS`) gültigen Bins des Events (Default 3). **Ausnahme R4:** R4 darf als einzige Regel über das Event-Fenster hinausschauen und nutzt die Historie der letzten 7 Tage.

| Regel | Auslöser (Default) | Ursache (`root_cause`) |
|---|---|---|
| R1 Yaw | Median(\|`yaw_error_deg`\|) > 8° **und** Streuung < 3° (systematisch, nicht zufällig) | Fehlausrichtung der Gondel (Yaw-Error) |
| R2 Pitch | mittlerer Pitch-Winkel unterhalb Nennwind > 5° über dem Erwartungswert | Pitch-Fehlstellung |
| R3 Temperatur | `generator_temp_c` > 95 °C bei gleichzeitigem Leistungsrückgang | Generator-Überhitzung / Leistungsreduzierung |
| R4 Verschmutzung | moderate Abweichung (12–25 %), steigender Trend: Steigung der linearen Regression von `deviation_pct` aller gültigen Bins der letzten 7 Tage > 0,5 %/Tag (`DIAG_SOILING_TREND_PCT_PER_DAY`), Yaw/Pitch/Temperatur unauffällig. Bei weniger als 7 Tagen Historie „nicht bewertbar“ | Verschmutzung / Rotorblatt-Ineffizienz |
| Fallback | keine Regel greift | Unklare Ursache – manuelle Prüfung empfohlen (Konfidenz niedrig) |

**Konfidenz:** nachvollziehbar und im Code dokumentiert (z. B. abhängig davon, wie deutlich die Schwelle überschritten wird und wie viele Bins die Regel stützen). Kein Zufall, kein Modell.

**`indicator_details`:** vollständige deutsche Sätze mit echten Zahlen, z. B.
„Mittlerer Yaw-Fehler 11,2° (Schwelle 8°) über 3 Messintervalle, Streuung 1,4°. Ist-Leistung im Mittel 17 % unter Soll-Kennlinie."
Mehrere zutreffende Regeln → mehrere `DiagnosticLog`-Einträge.

---

## 6. Backend-API (lesend, unter `/api/v1`)

`GET /health` · `GET /turbines` · `GET /turbines/{id}/telemetry?from&to` · `GET /turbines/{id}/power-curve` (Referenzkurve + Ist-Punkte inkl. Kennzeichnung gefilterter Bins) · `GET /events?turbine_id&severity&status` · `GET /events/{id}` (inkl. Diagnosen) · `GET /pipeline/status` (Queue-Tiefe, DLQ-Anzahl, letzter Bin je Turbine) · `POST /ingest/telemetry`.
OpenAPI-Doku unter `/api/docs`.

---

## 7. Simulator

Konfigurierbar per `.env`, **deterministisch** per Seed (reproduzierbar für Demo und Tests):

- `SIM_TURBINE_COUNT` (Default 3), `SIM_SAMPLE_INTERVAL_S`, **`SIM_TIME_FACTOR`** (Zeitraffer, z. B. 60 → 1 s Realzeit = 1 Min simulierte Zeit, damit ein 10-Min-Bin in ~10 s entsteht und die Demo in wenigen Minuten Ergebnisse zeigt)
- Windmodell (korreliert, mit Tagesgang), Leistung = Soll-Kennlinie + Rauschen
- **Szenarien je Turbine:** T1 gesund · T2 systematischer Yaw-Error ~12° ab Zeitpunkt X · T3 schleichende Verschmutzung (Leistung sinkt über Tage um ~15 %)
- **Ereignisse:** Sturmphase (> 25 m/s mit 0 kW) → darf **keinen** Alarm auslösen; kurze Böen-Einbrüche → dürfen **keinen** Alarm auslösen
- `SIM_MALFORMED_RATE` (Default 2 %): fehlerhafte Nachrichten (negativer Wind, fehlender Timestamp, unbekannte Turbine) → landen in der DLQ

---

## 8. Dashboard (Streamlit, Port 8501, per Gateway auch unter `/`)

Greift **nur über die Backend-API** zu, nicht direkt auf die Datenbank. Automatische Aktualisierung. Seiten:

1. **Übersicht:** Turbinenkarten mit Ampelstatus, aktuelle Abweichung, offene Events
2. **Power Curve:** Ist-Punkte vs. Soll-Kennlinie mit ±12-%-Band; gefilterte Phasen (Sturm/Schwachwind) sichtbar anders dargestellt
3. **Events & Diagnose:** Event-Liste, Detailansicht mit Ursache, Konfidenz und den Indikatoren im Klartext
4. **Pipeline-Status:** Queue-Tiefe, DLQ-Anzahl, letzter Datenempfang

---

## 9. Konfiguration

Alles über `.env` (mit kommentierter `.env.example`, keine Secrets im Repo): DB- und Broker-Zugang, Queue-Namen, alle Schwellwerte aus Abschnitt 5, Simulator-Parameter, Log-Level, Aufbewahrungsdauer.

---

## 10. Tests und Qualität

**pytest, Domänenlogik ohne Datenbank:**

- **Validierung:** gültig · `wind_speed_ms < 0` · fehlender `timestamp` · naive Zeitzone · unbekannter `status_flag` · `NaN` · unbekannte Turbine · < 200 ms
- **Preprocessing:** 0 kW bei Wind > 25 m/s wird gefiltert · Schwachwind gefiltert · korrekte 10-Min-Mittelwerte · zu wenige Samples → Bin ungültig
- **Power-Curve-Analyzer:** Interpolation korrekt · oberhalb Nennwind konstant · 11 % → kein Event · 13 % im Fenster → Event · 15 % nur < 5 Min (Böe) → **kein** Event · Severity-Grenzen · gefilterter Bin löst nie aus
- **Diagnose:** Yaw 9° systematisch → Ursache „Fehlausrichtung der Gondel" mit Indikatortext · Yaw 7° → keine R1 · hohe Streuung → keine R1 · Fallback-Fall

**Integration:** `scripts/smoke_test.sh` startet den Stack, wartet auf Healthchecks, prüft per API, dass (a) Telemetrie ankommt, (b) die DLQ gefüllt wird, (c) für T2 ein Yaw-Event mit Diagnose entsteht, (d) der Sturm **kein** Event erzeugt.

**Qualität:** `ruff` und `mypy` ohne Fehler; Coverage ≥ 80 % für `preprocessing`, `analysis`, `diagnostics`, `schemas`; GitHub-Actions-Workflow für Lint + Tests.

---

## 11. Abnahmekriterien (Definition of Done)

- `cp .env.example .env && docker compose up --build` startet alles fehlerfrei, alle Healthchecks grün
- Dashboard unter `http://localhost:8080` erreichbar, RabbitMQ-UI unter 15672
- Nach ≤ 5 Minuten Demo-Laufzeit (mit `SIM_TIME_FACTOR`) sichtbar: Yaw-Event für T2 mit erklärender Diagnose, Verschmutzungs-Verdacht für T3, **kein** Alarm für T1 und für Sturm/Böen
- Fehlerhafte Nachrichten erscheinen in der DLQ und im Pipeline-Status
- `pytest`, `ruff`, `mypy` laufen grün
- README (deutsch): Start, Architekturüberblick, Konfiguration, Tests, Troubleshooting

---

## 12. Meilensteine

| # | Inhalt | Prüfung |
|---|---|---|
| M0 | Repo-Gerüst, `docker-compose` mit Postgres + RabbitMQ + Healthchecks, `.env.example`, CI-Skelett | `docker compose up` grün |
| M1 | Datenmodell, Alembic-Migration, Seed (Turbinen, Kennlinie) | Migration läuft, Seed vorhanden |
| M2 | Pydantic-Validierung + Tests (TDD) | Tests grün |
| M3 | Ingestion: Publisher, Consumer, DLQ, `POST /ingest`, Simulator (Basis) | Nachrichten in `raw_telemetry`, Fehler in DLQ |
| M4 | Preprocessing/Schutzfilter + Celery Beat/Worker + Tests | Bins in `telemetry_data`, Sturm gefiltert |
| M5 | Power-Curve-Analyzer + Events + Tests | Böe: kein Event, Defekt: Event |
| M6 | Diagnostic Engine + Tests, Simulator-Szenarien vollständig | Yaw-Event mit Indikatortext |
| M7 | Backend-API, Dashboard, Nginx-Gateway | Alle Dashboard-Seiten funktionieren |
| M8 | Smoke-Test, README, CI, Aufräumen | Abschnitt 11 erfüllt |
