# WindMon · Projektstand in Jira

**12 von 17 ausgewählten Aufgaben sind umgesetzt.** Vier Anforderungen aus den Nutzertests sind offen. Bei einer weiteren Beobachtung muss das Team zunächst die Ursache klären.

Die Jira-Aufnahmen vom **20.12.2026** dokumentieren rückblickend den [Stand des Repositorys vom 16.12.2026](https://github.com/Ramez147/windmon/tree/ccec5c7baf96d02d6ab2bc7eb7b0e1223695433a). Die 17 Tickets wurden am 20.12. erfasst. Wann das Team die Funktionen entwickelt hat, zeigen die verlinkten Commits und [das Projektprotokoll](../../PROGRESS.md).

## Dashboard

![Jira-Dashboard mit Statusdiagramm, Verteilung der Labels und beiden Aufgabenlisten](screenshots/02_Jira_Dashboard.png)

| Jira-Status | Label | Tickets | Anzahl | Bedeutung |
| --- | --- | --- | ---: | --- |
| Done | `wm-umgesetzt` | KAN-4 bis KAN-15 | 12 | Umsetzung im Repository dokumentiert |
| To Do | `wm-offen` | KAN-16 bis KAN-19 | 4 | Anforderungen aus den Nutzertests |
| To Do | `wm-klaerung` | KAN-20 | 1 | Ursache der Offline-Anzeige von T4 prüfen |

Das Diagramm zählt Aufgaben. Die rund 71 % beziehen sich auf die ausgewählten Tickets. Der verbleibende Arbeitsaufwand lässt sich daraus nicht ableiten.

## Kanban-Board

![WindMon mit fünf Karten in To Do und zwölf in Done. Idea, In Progress und In Review sind leer.](screenshots/01_Jira_Kanban.png)

Für die Momentaufnahme lagen keine bestätigten Zwischenstände zu laufender Entwicklung oder Prüfung vor. Die Spalten „In Progress“ und „In Review“ bleiben deshalb leer.

## Vom Nutzertest zum Ticket

Im [Nutzertest E6](https://github.com/Ramez147/windmon/blob/ccec5c7baf96d02d6ab2bc7eb7b0e1223695433a/FEEDBACK.md#L20) verwechselte eine Testperson das Toleranzband der Leistungskurve mit dem Windbereich der Anlage von 3 bis 25 m/s. Für **KAN-17** ergeben sich daraus drei vorgeschlagene Abnahmekriterien.

- Die Achsen benennen die Windgeschwindigkeit in m/s und die Leistung in kW.
- Die Legende unterscheidet Sollwerte, Istwerte und markierte Abweichungen.
- Ein kurzer Text erklärt, wie sich das Toleranzband um die Sollleistung vom Windbereich der Anlage unterscheidet.

![KAN-17 mit Abnahmekriterien, Verweis auf E6 und Status To Do](screenshots/03_Jira_Ticket.png)

## Umgesetzte Aufgaben

![KAN-4 bis KAN-15 mit Status Done und dem jeweiligen Wert im Feld Resolution](screenshots/04_Jira_Completed.png)

Der Filter zählt nach `Status`. KAN-4 steht auf `Done`, obwohl das separate Feld `Resolution` noch `Unresolved` anzeigt. Die übrigen elf abgeschlossenen Tickets zeigen in beiden Feldern `Done`.

Die Entwicklung lässt sich unter anderem über vier zusammengeführte Pull Requests nachvollziehen.

| Pull Request | Änderung |
| --- | --- |
| [#1](https://github.com/Ramez147/windmon/pull/1) | Umstellung des Dashboards auf Next.js |
| [#2](https://github.com/Ramez147/windmon/pull/2) | Turbinenverwaltung, Parkkarte und Vergleich im Cockpit |
| [#3](https://github.com/Ramez147/windmon/pull/3) | Berichte, Datenexporte und überarbeitete Übersicht |
| [#4](https://github.com/Ramez147/windmon/pull/4) | Vorbereitung des Serverbetriebs mit HTTPS |

## Offene Anforderungen und Prüfauftrag

![Fünf Aufgaben von KAN-16 bis KAN-20 mit Status To Do](screenshots/05_Jira_Feedback.png)

Die nächsten Schritte folgen aus dem [Feedback E5 bis E9](https://github.com/Ramez147/windmon/blob/ccec5c7baf96d02d6ab2bc7eb7b0e1223695433a/FEEDBACK.md#L19-L23).

| Ticket | Feedback | Nächster Schritt |
| --- | --- | --- |
| KAN-16 | E5 | In der Übersicht pro Warnung Hauptindikator und Kurzursache nennen. |
| KAN-17 | E6 | Achsen, Legende und Toleranzband der Leistungskurve erklären. |
| KAN-18 | E7 | Diagnose um Messwerte, betroffene Komponente und nächsten Prüfschritt ergänzen. |
| KAN-19 | E8 | Wartungshistorie und offene Serviceaufgaben im Cockpit zeigen. |
| KAN-20 | E9 | Im Demo-Szenario den Zustand von T4 mit dem letzten Messzeitpunkt und der Anzeige vergleichen. |

Bei **KAN-20** ist noch offen, ob die Demo ausgefallen ist oder ob der Zustand `STOPPED` missverständlich als „offline“ erschien. Erst nach dieser Prüfung lässt sich entscheiden, ob eine Korrektur nötig ist.

## Quellen und Filter

[WindMon_Jira.csv](WindMon_Jira.csv) enthält die 17 Aufgaben mit Quellen, Beschreibungen und Labels. Alle Einträge sind bereits in Jira erfasst. Ein erneuter Import kann Duplikate erzeugen.

Der gespeicherte Filter „WindMon – Alle Projektaufgaben“ schließt die drei Beispielaufgaben über die Auswahl der Labels aus.

```jql
project = KAN AND labels IN ("wm-umgesetzt", "wm-offen", "wm-klaerung")
ORDER BY key ASC
```

Die beiden Listen verwenden diesen Filter in der WindMon-Instanz unter der ID `10002`.

| Liste | JQL |
| --- | --- |
| Offene Anforderungen | `filter = 10002 AND status != "Done" ORDER BY key ASC` |
| Abgeschlossene Aufgaben | `filter = 10002 AND status = "Done" ORDER BY key ASC` |

### Ergänzende Grafiken für die Präsentation

Die fünf SVG-Grafiken fassen den GitHub-Stand vom 16.12.2026 zusammen. Das [Feedback-Board](02_Feedback_Board.svg) zeigt die acht Aufgaben aus E1 bis E3 und E5 bis E9. E4 bestätigte die Verständlichkeit der Markierungen und führte zu keiner eigenen Aufgabe.

[Überblick](01_Ueberblick.svg) · [Beispiel E6](03_Ticket_E6.svg) · [Pull Requests](04_Pull_Requests.svg) · [Vom Interview zur Umsetzung](05_Interview_Umsetzung.svg)

### Dokumentation

Ghaleb Al-Wahbani hat das Jira-Board, die Filter und das Dashboard eingerichtet und die fünf Ansichten aufgenommen. Die Screenshots zeigen Ausschnitte der Jira-Ansichten. In den beiden Listen sind nur die Spalten „Work“, „Status“ und „Resolution“ abgebildet. Reihenfolge und Werte sind unverändert.
