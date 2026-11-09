# Präsentation 4 – Implementierung & Feedback-Runde (11.11.2026)

Vorbereitung je Kriterium: Kernaussage, Belege im Repo und was das Team noch ergänzen muss. Mit **TODO** markierte Stellen kann nur das Team füllen.

---

## 1. Demo zeigt Funktionsfortschritt seit P3

**TODO:** Datum von P3 und dort gezeigter Stand: ____________

**Implementierungsstand (Milestones laut Git):**

| Datum | Milestone | Ergebnis |
|---|---|---|
| 03.11. | M0–M2 | Repo, Docker-Stack, CI; Datenmodell mit Migration und Seed; Validierung der Messwerte |
| 03.11. | M3–M4 | Ingestion über RabbitMQ mit Dead-Letter-Queue; Simulator mit 8-Tage-Backfill; Schutzfilter und 10-Minuten-Aggregation |
| 03.11. | M5–M6 | Kennlinien-Analyse, Unterleistungs-Events, regelbasierte Diagnose R1–R4, Fehlerszenarien im Simulator |
| 03.11. | M7 | Lese-API, erstes Dashboard (Streamlit), Nginx-Gateway |
| 08.11. | M7b | Dashboard neu in Next.js |
| 08.11. | M9 | Turbinen zur Laufzeit anlegen |
| 08.11. | M10 | weitere SCADA-Größen, Seiten „Messwerte“ und „Park-Vergleich“ |
| 08.11. | M11 | Anlagen-Cockpit (Temperaturen, Komponenten, Verluste, IEC 61400-26) |
| 08./09.11. | M12, M12b | Satellitenkarte mit Koordinaten, Position bearbeiten, neue Power Curve, einheitliches Design |

**Demo:** Drehbuch in [DEMO.md](DEMO.md), etwa 12–15 Minuten. Stack mindestens 10 Minuten vorher frisch starten (Backfill). Für die Satellitenkarte Internet sicherstellen.

**Vorschlag für den Ablauf:**
1. Kurz das Problem: Unterleistung erkennen **und erklären**.
2. Live: Übersicht mit Karte → Power Curve T3 → Event T2 mit Diagnose → Cockpit T4 → Turbine live anlegen.
3. Robustheit: Backend stoppen, Dashboard bleibt bedienbar und erholt sich.

---

## 2. Implementierung ist konsistent mit Architektur/Entwurf und gut strukturiert

**Kernaussage:** Der Entwurf aus `SPEC.md` ist 1:1 umgesetzt. Die eine große Abweichung (Streamlit → Next.js) ist begründet dokumentiert.

**Belege:**
- [SPEC.md](SPEC.md): verbindliche Spezifikation, Abschnitt §12 mit allen Milestones.
- [ARCHITEKTUR.md](ARCHITEKTUR.md): Begründungen (Event-Time, Zustand nur in der DB, Lock pro Turbine, Wechsel zu Next.js mit Kosten).
- [TRACEABILITY.md](TRACEABILITY.md): jede Anforderung → automatischer Test.
- Code-Struktur folgt den Schichten:
  - **pure Fachlogik:** `backend/app/preprocessing`, `analysis`, `diagnostics`, `schemas`
  - **Adapter:** `tasks` (Celery/DB), `ingestion` (RabbitMQ), `api` (FastAPI), `repositories` (SQL)
  - **Oberfläche:** `dashboard/src`, nur über die REST-API
- API-Vertrag: TypeScript-Typen werden aus dem OpenAPI-Schema erzeugt; die CI prüft, dass sie aktuell sind.

**Folie:** Architekturdiagramm (README, Abschnitt „Architektur“) plus eine Zeile pro Schicht mit Beispielordner.

---

## 3. Coding-Standards sind vereinbart und werden eingehalten

**Kernaussage:** Die Standards sind in [CONTRIBUTING.md](CONTRIBUTING.md) zusammengefasst und werden **automatisch** geprüft, lokal und in der CI.

**Belege für „eingehalten“:**
- `bash scripts/check.sh` läuft grün. Zahl der Tests (Stand 09.11.):

  | Paket | Prüfungen | Tests |
  |---|---|---|
  | Backend | Ruff, Format, Mypy strict | 427 |
  | Simulator | Ruff, Format, Mypy | 52 |
  | Dashboard | ESLint, TypeScript, API-Typen | 75 |
  | Browser (Playwright, gemockt) | – | 9 |

- GitHub-CI: `.github/workflows/ci.yml`.
- Konfiguration: `backend/pyproject.toml` (Ruff, Mypy), `dashboard/eslint.config.mjs`, `.gitattributes` (LF).

**TODO für „vereinbart“:**
- [ ] `CONTRIBUTING.md` im Team durchgehen und bestätigen; Datum und Teilnehmende oben im Dokument eintragen.
- [ ] Falls es schon eine frühere Absprache gab (Protokoll, Chat), als Beleg verlinken.

---

## 4. Commits sind kontinuierlich und auf mehrere Teammitglieder verteilt

**Ehrlicher Ist-Stand (git):**
- 24 Commits.
  - 23 von einer Person; mit `.mailmap` zusammengeführt, vorher unter zwei Namen und zwei E-Mail-Adressen.
  - 1 vom Copilot-Bot.
- Verteilung über die Zeit:

  | Datum | Commits |
  |---|---|
  | 03.11. | 15 |
  | 08.11. | 7 |
  | 09.11. | 2 |

- Seit M9 sind die Commits mit KI-Unterstützung entstanden und als `Co-Authored-By` gekennzeichnet.
- Die Commits M9–M12b liegen auf dem Branch `feature/turbine-management` und sind **noch nicht auf GitHub**.

Dieses Kriterium ist **derzeit nicht erfüllt**. Nicht beschönigen, sondern Ursache und Gegenmaßnahme zeigen.

**TODO:**
- [ ] Beiträge der anderen Teammitglieder sammeln, die nicht im Repo stehen (z. B. Anforderungen, Interviews, Entwurf, Tests im Browser, Folien), mit Belegen.
- [ ] Klären, wie das Team die Verteilung in der Präsentation erklärt.
- [ ] Kursregeln zur Nutzung von KI-Werkzeugen prüfen und die Nutzung offen benennen.
- [ ] Branch pushen und als Pull Request öffnen. Ein **anderes** Teammitglied reviewt und merged; das ist dann ein sichtbarer Beitrag.
- [ ] Ab jetzt: Aufgaben verteilen, jede Person auf eigenem Feature-Branch mit eigener Git-Identität, Merge nur per PR mit Review (siehe CONTRIBUTING.md, Abschnitt 5).

---

## 5. Weiteres reales Feedback und abgeleitete Änderungen sind dargestellt

**Kernaussage:** Feedback wird in [FEEDBACK.md](FEEDBACK.md) mit abgeleiteter Änderung und Commit nachverfolgt.

**Vorhanden:** Internes Review-Feedback I1–I9 mit Änderungen und Commits (z. B. Karte statt Parkplan, Position bearbeiten, Power Curve).

**TODO (externes Feedback fehlt noch):**
- [ ] Feedback aus P3 eintragen (Dozierende, andere Teams).
- [ ] Mindestens 1–2 echte Rückmeldungen einholen, z. B.:
  - kurze Demo für eine Person aus dem Umfeld Windenergie, Energiegenossenschaft oder Servicetechnik;
  - ersatzweise ein Nutzertest mit Kommilitonen, 3 Fragen.

  Mögliche Fragen:
  1. Verstehst du ohne Erklärung, welche Anlage ein Problem hat und warum?
  2. Was fehlt dir, um daraus eine Handlung abzuleiten?
  3. Was ist unklar oder überflüssig?
- [ ] Je Rückmeldung eintragen: Rolle, Datum, Aussage, abgeleitete Änderung (umgesetzt oder geplant).

**Folie:** Tabelle „Feedback → Änderung → Commit“ mit 3–5 Zeilen, davon möglichst die Hälfte extern.
