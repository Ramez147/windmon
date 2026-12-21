# Coding-Standards und Arbeitsweise

> **Status: Beschlossen.** Dieses Dokument fasst die Regeln zusammen, die im Code und in den Prüfungen gelten. Es wurde im Team besprochen und bestätigt.
>
> Beschlossen am: 11.11.2026 (als vereinbarte Standards vorgestellt in Präsentation P4) · Teilnehmende: Zohal, William, Ramez, Ghaleb, Susanna

Die fachlichen Anforderungen stehen in [SPEC.md](SPEC.md), die Begründungen der Architektur in [ARCHITEKTUR.md](ARCHITEKTUR.md).

## 1. Sprache

| Was | Sprache |
|---|---|
| Code, Bezeichner, Kommentare, Commit-Nachrichten | Englisch |
| Oberfläche, Diagnose-Texte, README, Spezifikation, Doku | Deutsch |

Zahlen und Zeiten in der Oberfläche im deutschen Format („2.000 kW“, „17,4 %“). Zeiten intern immer als UTC mit Zeitzone (`TIMESTAMPTZ`), angezeigt in Ortszeit mit UTC im Tooltip.

## 2. Architekturregeln

- **Fachlogik ist pure:** `schemas` (Validierung), `preprocessing`, `analysis`, `diagnostics` haben keine Ein-/Ausgabe (keine Datenbank, kein Netzwerk, keine Uhr). Sie werden **test-first** geschrieben.
- **Adapter sind dünn:** Datenbank (`repositories`, `tasks`), RabbitMQ (`ingestion`), FastAPI (`api`) und Celery rufen die Fachlogik auf. Sie enthalten selbst keine Fachregeln.
- **Keine erfundenen Fachwerte:** Jeder Schwellwert kommt aus `Settings` (`.env`). Eine neue Variable kommt mit deutschem Kommentar in `.env.example`; `scripts/check_env.py` prüft das.
- **Das Dashboard spricht nur mit der API**, nie mit der Datenbank. API-Typen werden aus dem OpenAPI-Schema generiert, nicht von Hand geschrieben.
- **Neue fachliche Entscheidungen** kommen zuerst in `SPEC.md`, dann in den Code.

## 3. Stil und Werkzeuge

| Bereich | Werkzeug | Regel |
|---|---|---|
| Python (Backend, Simulator) | Ruff | Zeilenlänge 100; Regeln E, F, W, I, B, UP, N, SIM, RUF; `ruff format` |
| Python | Mypy | `strict` für `app` und `tests` im Backend; Simulator mit typisierten Funktionen |
| TypeScript (Dashboard) | ESLint, `tsc` | Next.js-Regeln (core-web-vitals, typescript), keine Typfehler |
| API-Vertrag | `check-api-types` | `api-types.ts` muss zum Backend-Schema passen |
| Alle Dateien | `.gitattributes` | LF-Zeilenenden |

Weitere Konventionen:
- Python 3.12, Node 22.
- UUID-Primärschlüssel; Enums als `VARCHAR` mit CHECK-Constraint.
- Datenbankänderungen nur über Alembic-Migrationen.
- Oberfläche barrierearm: Status nie nur über Farbe (immer Text oder Symbol dazu), jede Grafik mit Tabellen- oder Textalternative.

## 4. Tests

- Unit-Tests für jede Fachfunktion; Integrationstests für Datenbank-Jobs und API.
- Integrationstests teilen sich eine Test-Datenbank: auf Differenzen oder eindeutige Schlüssel prüfen, nicht auf absolute Zeilenzahlen.
- Welche Anforderung welcher Test abdeckt, steht in [TRACEABILITY.md](TRACEABILITY.md).

Vor jedem Commit bzw. Pull Request:

```bash
bash scripts/check.sh
```

Das prüft Ruff, Format, Mypy und Pytest (Backend, Simulator) sowie ESLint, TypeScript, API-Typen und Vitest (Dashboard). Dieselben Prüfungen laufen in der GitHub-CI.

## 5. Git-Arbeitsweise

- `main` ist immer lauffähig. Gearbeitet wird auf Feature-Branches (`feature/<thema>`).
- Änderungen kommen per **Pull Request** nach `main`, mit mindestens einem Review durch ein anderes Teammitglied und grüner CI.
- Commit-Nachrichten auf Englisch, im Imperativ, mit Milestone-Präfix, wenn passend: `M12: interactive park map with turbine coordinates`, `fix: …`, `docs: …`, `chore: …`.
- Kleine, zusammenhängende Commits; nach jedem Milestone Eintrag in [PROGRESS.md](PROGRESS.md).
- Jede Person committet mit ihrer eigenen, gleichbleibenden Git-Identität (`git config user.name` / `user.email`).
- Mit KI-Werkzeugen erzeugte Änderungen werden im Commit gekennzeichnet (`Co-Authored-By`) und vor dem Commit von der verantwortlichen Person geprüft.

## 6. Definition of Done

Ein Milestone ist fertig, wenn:
1. die Anforderung in `SPEC.md` steht,
2. `scripts/check.sh` grün ist,
3. `docker compose up --build` einen gesunden Stack ergibt und die Funktion im Browser geprüft ist,
4. `PROGRESS.md` aktualisiert und der Stand committet ist.
