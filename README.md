# WindMon

Transparentes, erklärbares Underperformance-Monitoring für Windkraftanlagen, gedacht für kleine Betreiber und Energiegenossenschaften. WindMon zeigt nicht nur, *dass* eine Anlage zu wenig liefert, sondern auch *warum*: mit einer regelbasierten, nachvollziehbaren Diagnose statt einer Blackbox.

Der MVP läuft ausschließlich mit **simulierten** SCADA-Daten. Auch die Leistungskennlinie ist generisch und simuliert, keine Herstellerkurve.

## Start

Voraussetzung: Docker mit Compose. Empfohlen sind **4 CPUs und 6 GB RAM** für Docker (Docker Desktop → Settings → Resources bzw. `.wslconfig` unter WSL2).

```bash
cp .env.example .env
docker compose up --build
```

| Was | Adresse |
|---|---|
| Dashboard | http://localhost:8080 |
| API-Dokumentation | http://localhost:8080/api/docs |
| RabbitMQ-Oberfläche (Zugang aus `.env`) | http://localhost:15672 |

Beim Start spielt der Simulator 8 Tage Historie ein (etwa 277.000 Nachrichten). Bis alles aggregiert und analysiert ist, vergehen ab Simulator-Start **etwa 3–5 Minuten**. Das ist ein Richtwert und hängt stark von den Docker-Ressourcen ab; bei ausgelasteter VM wurden über 8 Minuten gemessen. Während dieser Zeit zeigt das Dashboard „Backfill läuft“ und graue Ampeln.

Danach läuft der Simulator in Echtzeit weiter, neue 10-Minuten-Werte kommen also alle 10 Minuten. Einen Rundgang beschreibt [DEMO.md](DEMO.md).

Stoppen, die Daten bleiben erhalten (mit `-v` werden sie gelöscht):

```bash
docker compose down
```

## Funktionen

| Seite | Inhalt |
|---|---|
| Übersicht | Ampel je Anlage, offene Meldungen, interaktive Satellitenkarte mit den Anlagen an ihren Koordinaten |
| Power Curve | Ist-Werte gegen Soll-Kennlinie mit Toleranzgrenze, Werte unter Toleranz hervorgehoben, Filtergründe |
| Anlagen-Cockpit | Leistung, Temperaturen mit Warngrenzen, Komponentenzustand, Verluste nach Ursache, IEC-61400-26-Zeitanteile |
| Messwerte | Zeitreihen der 10-Minuten-Werte, Windrose |
| Park-Vergleich | Energie, Verfügbarkeit und Abweichung aller Anlagen je Tag |
| Events & Diagnose | Unterleistungs-Events mit regelbasierter Ursache, Konfidenz und Handlungshinweis |
| Pipeline | Datenfluss, Warteschlangen, Datenaktualität je Anlage |
| Turbinen | Stammdaten und Kartenposition, neue Anlagen mit eigener Kennlinie anlegen |

## Architektur

```
Simulator ──AMQP──> RabbitMQ ──> Ingestion ──> raw_telemetry (PostgreSQL)
                       │ ungültig                     │
                       └──> DLQ          Celery Beat + Worker
                                         Aggregation (10-Min-Bins, Schutzfilter)
                                                      ▼
                                         telemetry_data ──> Power-Curve-Analyse
                                                      ▼
                                         Events ──> Diagnose (Regeln R1–R4)
Browser ──> Nginx-Gateway (:8080) ─┬─ /      ──> Dashboard (Next.js)
                                   └─ /api/  ──> Backend (FastAPI) ──> PostgreSQL
```

Der Browser spricht auf demselben Origin mit dem Gateway. Das Dashboard hat keinen Datenbankzugriff, keine Datenbank-Variablen und keine Datenbank-Pakete. Die Begründungen stehen in [ARCHITEKTUR.md](ARCHITEKTUR.md), die Anforderungen in [SPEC.md](SPEC.md).

## Konfiguration

Alles steht in `.env`; [.env.example](.env.example) dokumentiert jede Variable. `scripts/check_env.py` prüft, dass Datei und Code übereinstimmen.

Die Dashboard-Einstellungen (`DASHBOARD_REFRESH_S`, `DASHBOARD_API_TIMEOUT_S` und die Schwellen für Band und Gauge) werden zur **Laufzeit** gelesen. Eine Änderung braucht nur einen Neustart, keinen Neubau:

```bash
docker compose up -d dashboard
```

## Tests

```bash
bash scripts/check.sh              # Lint, Typen und Tests aller Pakete
bash scripts/smoke_test.sh --fresh # gesamter Stack mit Backfill, löscht vorher die Daten
bash scripts/fresh_clone_test.sh   # Abnahmeweg aus einem frischen Klon, löscht vorher die Daten
```

`check.sh` braucht Docker und Python, der Smoke-Test Docker und curl. Browser-Tests einzeln:

```bash
docker compose --profile dev run --rm --build web-e2e npx playwright test --project=mocked
```

Welche Anforderung wo geprüft wird, steht in [TRACEABILITY.md](TRACEABILITY.md).

## Troubleshooting

| Beobachtung | Ursache und Abhilfe |
|---|---|
| Ampeln grau, Hinweis „Backfill läuft“ | Normal in den ersten Minuten. |
| `dependency failed to start`, ein Dienst ist `unhealthy` | `docker compose ps` und `docker compose logs <dienst>` prüfen. Nach großen Image-Builds können die Python-Dienste auf einer ausgelasteten VM Minuten bis zum Start brauchen; ein zweites `docker compose up -d --wait` hilft. |
| Dashboard meldet „Daten derzeit nicht verfügbar“ | Das Backend antwortet nicht: `docker compose logs backend`. Die Seite erholt sich von selbst, sobald es wieder läuft. |
| Port 8080 oder 15672 belegt | `GATEWAY_HOST_PORT` bzw. `RABBITMQ_MANAGEMENT_HOST_PORT` in `.env` ändern. |
| Backfill sehr langsam | Docker-Ressourcen erhöhen. Für Experimente `SIM_BACKFILL_DAYS` senken; R4 braucht aber 7 Tage Historie. |
| DLQ `telemetry.dlq` wächst | Beabsichtigt: Der Simulator sendet 2 % fehlerhafte Nachrichten (`SIM_MALFORMED_RATE`). |
| Alte Daten stören die Demo | `docker compose down -v` löscht Datenbank und Queues. |
