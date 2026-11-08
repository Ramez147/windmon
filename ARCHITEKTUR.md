# WindMon-Architektur

Die verbindlichen Anforderungen stehen in [SPEC.md](SPEC.md). Dieses Dokument begründet die wichtigsten Entscheidungen.

## Überblick

| Dienst | Aufgabe |
|---|---|
| `simulator` | Erzeugt SCADA-Daten: 8 Tage Backfill, danach Echtzeit, mit einem gemeinsamen Zeitgeber |
| `rabbitmq` | Puffer zwischen Datenquelle und Verarbeitung, Dead-Letter-Queue für ungültige Nachrichten |
| `ingestion` | Validiert, schreibt in `raw_telemetry`, leitet Ungültiges mit Fehlergrund in die DLQ |
| `worker`, `beat` | Celery: Aggregation, Analyse, Diagnose, Aufräumen |
| `backend` | FastAPI: Lese-API und `POST /ingest` |
| `dashboard` | Next.js: Oberfläche, spricht nur über die API |
| `gateway` | Nginx: einziger Zugang, `/` zum Dashboard, `/api/` zum Backend |
| `postgres` | Persistenz (PostgreSQL 16) |

## Wichtige Entscheidungen

- **Fachlogik als reine Funktionen:** Validierung, Filter, Analyse und Diagnose haben keine Ein-/Ausgabe und sind test-first entwickelt. Datenbank, RabbitMQ und FastAPI sind dünne Adapter.
- **Event-Time statt Wanduhr:** Ein Bin gilt als abgeschlossen, wenn die Daten der Turbine sein Ende plus 30 s erreicht haben. So verhalten sich Backfill und Live-Betrieb gleich.
- **Zustand nur in der Datenbank:** Jeder Analyse-Lauf rekonstruiert seinen Zustand aus der DB und läuft in einer Transaktion. Kill-Tests belegen MD5-identische Ergebnisse.
- **Serialisierung pro Turbine:** Analyse und Diagnose teilen sich einen Advisory-Lock je Turbine.
- **Zusammenführung von Events:** Öffnet ein Event innerhalb von 24 h erneut, wird das alte fortgesetzt (`reopen_count`). Parameter allein beseitigen das Flattern nahe der Schwelle nicht robust, siehe `PROGRESS.md`.
- **Keine Geheimnisse im Dashboard:** Der Container bekommt nur seine eigenen Variablen, kein `env_file`.

## Wechsel des Dashboards von Streamlit zu Next.js

Das Dashboard war bis M7 eine Streamlit-App. Es wurde durch ein Next.js-Frontend ersetzt; das Python-Backend blieb dabei unverändert.

**Warum:**

- **Leitstand-Darstellung:** Das Kachel-Raster mit Parkplan, Gauges, eigener Navigation und zwei Designs lässt sich in Streamlit nur gegen das Framework bauen.
- **Stabile Adressen:** Jede Seite, jedes Event und jede Filterauswahl hat eine eigene URL.
- **Verhalten bei Ausfällen:** Lade-, Leer- und Fehlerzustände gibt es pro Kachel, und die Seite erholt sich, ohne die Verbindung neu aufzubauen.
- **Kaltstart:** Streamlit führt Skripte serverseitig aus und lud beim ersten Tabellen-Aufruf pandas und pyarrow, was über 10 s dauerte. Next.js liefert vorgebaute Assets aus.
- **Getypter Vertrag:** Die Typen werden aus dem OpenAPI-Schema generiert, die CI prüft ihre Aktualität.

**Was es kostet:** Ein zweiter Technik-Stack (Node.js, TypeScript) mit eigenen Abhängigkeiten, Tests und Images. Außerdem eine Datei mit dem API-Schema, die bei API-Änderungen neu erzeugt werden muss.

**Technische Festlegungen:**

- **ECharts statt Plotly.js:** Gauges sind eingebaut, das dunkle Design ist einfach umzusetzen, und über den modularen Import landen nur die benötigten Teile im Bundle. ECharts wird erst bei Bedarf und nur im Browser geladen.
- **Canvas-Scatter statt großem Datensatz-Modus:** Rund 1.150 Punkte laufen flüssig, und der Tooltip je Punkt mit dem Filtergrund bleibt erhalten.
- **SWR:** Abfragen mit Intervall; Antworten werden tief verglichen, sodass unveränderte Daten nicht neu zeichnen. SWR fragt auch nach Fehlern weiter ab, darauf beruht die Selbstheilung.
- **Einstellungen zur Laufzeit:** `NEXT_PUBLIC_*`-Werte werden beim Build eingebacken. Das Root-Layout liest die Werte deshalb pro Anfrage aus der Umgebung. `scripts/test_runtime_config.sh` belegt das mit demselben Image und zwei Werten.
- **Gleicher Origin:** Der Browser ruft relativ `/api/v1/...` über das Gateway auf. Das macht CORS überflüssig; das Backend musste nicht angepasst werden.
- **Docker-DNS im Gateway:** Nginx löst die Dienste pro Anfrage auf, damit ein neu gestarteter Container mit neuer IP erreichbar bleibt.

## Mögliche nächste Schritte

Diese Ideen aus den Design-Vorlagen fehlen bewusst, weil die API dafür keine Daten liefert:

- Parkplan mit echten Koordinaten
- Leistung des Parks in MW, Energieertrag, Wetterdaten
- Status von Simulator und Analyse als eigene Pipeline-Werte
- Kurzursache direkt in der Event-Liste (das Dashboard lädt sie derzeit pro offenem Event einzeln)
