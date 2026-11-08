# WindMon-Demo

Rundgang für etwa 10 Minuten. Alle Daten sind simuliert.

## Vorbereitung

```bash
docker compose down -v
docker compose up -d --build --wait
```

Dann http://localhost:8080 öffnen und warten, bis der Hinweis „Backfill läuft“ verschwindet (etwa 3–5 Minuten).

## Das Szenario

| Turbine | Simuliert | Erwartetes Ergebnis |
|---|---|---|
| T1 | gesund | kein Event |
| T2 | Gondel ab Tag 6 um 20° schräg | Event, Ursache Yaw-Fehler |
| T3 | Verschmutzung, Verlust steigt über 8 Tage auf 15 % | Event, Ursache Verschmutzung, mehrmals kurz unterbrochen |
| T4 | Rotorblätter ab Tag 7 um 8° falsch angestellt | Event, Ursache Pitch-Fehlstellung |
| alle | Sturm an Tag 5, Böen mehrmals täglich | darf **keinen** Alarm auslösen |

T2 kann gelb oder rot sein, je nach Startzeit: Die Abweichung liegt knapp unter der Grenze von 20 % für „mittel“, und die Schwere sinkt nie.

## Rundgang

1. **Übersicht:** Die Kennzahlen zeigen den Zustand des Parks, der Parkplan die vier Anlagen, die Meldungen die offenen Events. Ein Klick auf eine Anlage öffnet ihre Details. T1 bleibt grün, obwohl auch sie Sturm und Böen erlebt hat.
2. **Power Curve:** T1 wählen. Die Punkte liegen im grünen Band um die Soll-Kennlinie. Die grauen Punkte sind gefiltert (Schwachwind links, Sturm rechts); der Grund steht im Tooltip. Dann T2 und die letzten 24 Stunden wählen: Die Punkte liegen sichtbar unter dem Band.
3. **Events & Diagnose:** Das Event von T2 öffnen. Das ist das Kernversprechen: Ursache, Konfidenz, die Messwerte mit den Schwellen, was das bedeutet und was zu prüfen ist. Beim Event von T3 zeigt der Hinweis „kurz unterbrochen“, wie oft die Abweichung zwischendurch unter die Schließschwelle fiel.
4. **Pipeline:** Der Datenfluss mit dem Status je Stufe, soweit die API ihn kennt. Die fehlerhaften Nachrichten stammen absichtlich vom Simulator (2 %) und liegen mit Fehlergrund in der Dead-Letter-Queue.

## Robustheit zeigen

```bash
docker compose stop backend
```

Das Dashboard meldet nach spätestens etwa 15 Sekunden „Daten derzeit nicht verfügbar“ und im Kopf „getrennt“, ohne abzustürzen.

```bash
docker compose start backend
```

Die Seite erholt sich ohne Neuladen.
