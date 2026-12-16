# Feedback-Log

Hält fest, welches Feedback eingegangen ist und welche Änderung daraus folgte. Jede Zeile verweist auf den Commit bzw. Milestone, der sie umsetzt (Details in [PROGRESS.md](PROGRESS.md)).

**Quelle** unterscheidet:
- **extern:** Nutzerinnen und Nutzer, Stakeholder (Betreiber, Energiegenossenschaft, Servicetechnik), Dozierende, Testpersonen
- **intern:** Review im Team bzw. durch die Entwickler selbst

## A. Externes Feedback

> Von den Teammitgliedern auszufüllen: Wer (Rolle genügt), wann, in welchem Rahmen (Präsentation P3, Interview, Nutzertest), was genau gesagt wurde.

| # | Datum | Quelle (Rolle) | Rahmen | Feedback | Abgeleitete Änderung | Umgesetzt in | Status |
|---|---|---|---|---|---|---|---|
| E1 | 07.10.2026 | Studierende/Dozierende M.Sc. Wind Energy | Halbstrukturiertes Interview, vorgestellt in P2 (14.10.2026) | Branchenstandard sind 10-Minuten-Mittelwerte; Werte im Sekundentakt erzeugen Rauschen. | US-1.1 angepasst: Aggregation in 10-Minuten-Fenstern statt Live-Berechnung im Sekundentakt; weniger Last für FastAPI/PostgreSQL. | SPEC §3/§5.1, M4 `6b11f0e` | umgesetzt |
| E2 | 07.10.2026 | Studierende/Dozierende M.Sc. Wind Energy | Halbstrukturiertes Interview, vorgestellt in P2 (14.10.2026) | 0 kW bei Extremwind ist kein Defekt: Cut-in/Cut-out schaltet die Anlage bei Schwach- oder Starkwind automatisch ab. | Neue US-2.3.1: Betriebsbereich filtern; 0 kW bei Wind > 25 m/s als Schutzbetrieb werten, nicht als Fehler. | SPEC §5.1 (Schutzfilter) und §7 (Sturm-Hysterese), M4 `6b11f0e`, Falschalarm-Test M5 `d4e0999` | umgesetzt |
| E3 | 07.10.2026 | Studierende/Dozierende M.Sc. Wind Energy | Halbstrukturiertes Interview, vorgestellt in P2 (14.10.2026) | Hypothesen H1–H3 bestätigt: Kleine Betreiber werten SCADA-Daten kaum systematisch aus (H1), Enterprise-Lösungen sind zu teuer/aufwändig (H2), erklärbare Hinweise schaffen mehr Vertrauen als Blackbox-KI (H3). | Fokus auf regelbasierte, erklärbare Diagnose festgelegt (Epic 3 „keine Blackbox-KI“, US-3.1.1). | SPEC §5.3 (Diagnostic Engine, Regeln R1–R4), M6 `bd46725` | umgesetzt |
| E4 | 04.12.2026 (A), 06.12.2026 (B, C) | Testpersonen A, B, C (A: Wind Energy Engineering, etwas Erfahrung; B, C: M.Sc. Wind Energy) | Nutzertest mit Fragebogen auf windmon.duckdns.org | Anwendung übersichtlich und leicht zu bedienen; A und B bewerten die Nachvollziehbarkeit der Markierung mit „very well“. | Keine Änderung; bestätigt H3 (erklärbare Diagnose). | – | bestätigt |
| E5 | 04.12.2026 (A), 06.12.2026 (B) | Testpersonen A, B | Nutzertest mit Fragebogen | Ursache in der Übersicht nicht eindeutig: A nannte für T2 „hohe Windgeschwindigkeit“ (Szenario: Yaw-Fehler); B wünscht den Hauptindikator und eine kurze Erklärung der Alarmkriterien. | Neue Anforderung: Übersicht zeigt je Warnung Hauptindikator und Kurzursache, dazu eine kurze Erklärung der Alarmkriterien. | – | offen |
| E6 | 04.12.2026 (A), 06.12.2026 (B) | Testpersonen A, B | Nutzertest mit Fragebogen | Power Curve: Achseneinheiten, Legende (Soll/Ist/markiert) und Erklärung des Toleranzbands fehlen; A verwechselte das Toleranzband mit dem Windbereich 3–25 m/s. | Neue Anforderung: Achseneinheiten, Legende und Erklärung des Toleranzbands im Diagramm. | – | offen |
| E7 | 06.12.2026 | Testpersonen B, C | Nutzertest mit Fragebogen | Diagnose plausibel (C); B wünscht unterstützende Messwerte, Konfidenz, konkreten nächsten Schritt, betroffene Komponente und Hinweis zum sicheren Weiterbetrieb. | Neue Anforderung: Prüfhinweis um nächsten Schritt, Komponente/Sensor und Weiterbetriebs-Hinweis erweitern. | – | offen |
| E8 | 06.12.2026 | Testpersonen B, C | Nutzertest mit Fragebogen | Im Cockpit fehlen Wartungshistorie, letztes Wartungsdatum, offene Serviceaufgaben und empfohlene Maßnahmen. | Neue Anforderung: Wartungshistorie und offene Serviceaufgaben im Anlagen-Cockpit. | – | offen |
| E9 | 04.12.2026 | Testperson A | Nutzertest mit Fragebogen | T4 war zum Testzeitpunkt offline, das Cockpit war daher nicht bewertbar. | Klären, ob ein Ausfall der Demo vorlag oder ob das Pitch-Szenario (STOPPED) missverständlich als „offline“ erscheint. | – | zu klären |

## B. Internes Review-Feedback

| # | Datum | Feedback | Abgeleitete Änderung | Umgesetzt in |
|---|---|---|---|---|
| I1 | 08.11.2026 | Das Streamlit-Dashboard startet langsam (über 10 s beim ersten Tabellenaufruf) und lässt sich kaum als Leitstand gestalten. | Dashboard durch Next.js ersetzt, Backend unverändert; Begründung in [ARCHITEKTUR.md](ARCHITEKTUR.md). | M7b `8e105a4`, PR #1 `bae9ad9` |
| I2 | 08.11.2026 | Neue Anlagen lassen sich nur über den Seed anlegen. | Turbinen zur Laufzeit anlegen: API, Formular mit Kennlinie, Simulator übernimmt neue Anlagen automatisch. | M9 `f253894` |
| I3 | 08.11.2026 | Es werden nur Wind und Leistung gezeigt; weitere SCADA-Größen fehlen. | Windrichtung, Rotordrehzahl, Außentemperatur ergänzt; neue Seiten „Messwerte“ und „Park-Vergleich“. | M10 `f77e77a` |
| I4 | 08.11.2026 | Je Anlage fehlt eine Detailansicht wie in gängigen Monitoring-Werkzeugen (Tacho, Temperaturen, Komponenten). | Anlagen-Cockpit mit Komponententemperaturen, Wartungen und Störungen, Verlusten und IEC-61400-26-Zeitanteilen. | M11 `ee75d4f` |
| I5 | 08.11.2026 | Der Parkplan ist schematisch; die Anlagen sollen an echten Positionen auf einer zoombaren Satellitenkarte stehen. | Koordinaten im Datenmodell, interaktive Karte (Satellit/Karte, Zoom, Popup). | M12 `684ddfe` |
| I6 | 08.11.2026 | Bei der Prüfung im Browser: Die ersten Demo-Koordinaten lagen im Watt der Meldorfer Bucht. | Demo-Positionen auf Ackerflächen im Friedrichskoog verlegt. | M12 `684ddfe` |
| I7 | 09.11.2026 | Eine vorher angelegte Turbine (Nord-1) erscheint nicht auf der Karte. | Position nachträglich setzen und entfernen (API und Turbinen-Seite); Hinweis in der Übersicht. | M12b `cf4e850` |
| I8 | 09.11.2026 | Die Power Curve wirkt unruhig; die Seiten sehen nicht einheitlich gestaltet aus. | Power Curve mit Toleranzgrenze und hervorgehobener Unterleistung; einheitliches Design, deutsche Zahlen in allen Diagrammen. | M12b `cf4e850` |
| I9 | 09.11.2026 | Nach einem Neustart war die Karte zu weit herausgezoomt. | Karte passt sich an ihre endgültige Größe an. | `7c9032b` |
