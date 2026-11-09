# WindMon-Demo

Rundgang für etwa 12–15 Minuten. Alle Daten sind simuliert, auch die Leistungskennlinie und die Koordinaten der Anlagen.

## Vorbereitung

Mindestens 10 Minuten vor der Demo:

```bash
docker compose down -v
docker compose up -d --build --wait
```

Dann http://localhost:8080 öffnen und warten, bis der Hinweis „Backfill läuft“ verschwindet (etwa 3–5 Minuten, auf schwachen Rechnern länger). Die Satellitenkarte braucht Internet; ohne Internet bleibt sie grau, Marker und Liste funktionieren trotzdem.

`down -v` löscht auch per Dashboard angelegte Turbinen. Das ist gewollt: Im Rundgang wird eine Turbine live angelegt (Schritt 7).

Wer den Stack nur nach einer Pause wieder startet (`docker compose up -d --wait`), sieht zunächst graue Ampeln: Der Simulator spielt die Lücke nach.

## Das Szenario

| Turbine | Simuliert | Erwartetes Ergebnis |
|---|---|---|
| T1 | gesund; Getriebeöl wird über 8 Tage langsam wärmer | kein Event; im Cockpit steigende Getriebeöl-Temperatur |
| T2 | Gondel ab Tag 6 um 20° schräg | Event, Ursache Yaw-Fehler |
| T3 | Verschmutzung, Verlust steigt über 8 Tage auf 15 % | Event, Ursache Verschmutzung, mehrmals kurz unterbrochen |
| T4 | Rotorblätter ab Tag 7 um 8° falsch angestellt | Event, Ursache Pitch-Fehlstellung |
| alle | Sturm an Tag 5, Böen mehrmals täglich | darf **keinen** Alarm auslösen |
| alle | je eine geplante Wartung und zufällige Störungen | im Cockpit als Zeitanteile nach IEC 61400-26, kein Alarm |

T2 kann gelb oder rot sein, je nach Startzeit: Die Abweichung liegt knapp unter der Grenze von 20 % für „mittel“, und die Schwere sinkt nie.

## Rundgang

1. **Übersicht:**
   - Die Kennzahlen zeigen den Zustand des Parks, der Status-Balken die Verteilung der Ampeln.
   - Die **Parkkarte** zeigt die Anlagen an ihren Koordinaten auf dem Satellitenbild:
     - Zoomen und verschieben.
     - Oben rechts auf „Karte“ (OpenStreetMap) umschalten.
     - „Alle Turbinen“ stellt den Ausschnitt wieder her.
   - Ein Klick auf einen Marker öffnet Popup und Details. T1 bleibt grün, obwohl auch sie Sturm und Böen erlebt hat.
2. **Power Curve:**
   - T1 wählen: Die blauen Punkte liegen an der Soll-Kennlinie, oberhalb der gestrichelten Toleranzgrenze. Graue Ringe sind nicht bewertet (Schwachwind links, Sturm rechts); der Grund steht im Tooltip.
   - Dann T3 wählen: Rote Punkte liegen unter der Toleranz. Die Kachel „Auswertung“ zeigt den Anteil und die mittlere Abweichung.
3. **Events & Diagnose:** Das Event von T2 öffnen. Das ist das Kernversprechen:
   - Ursache und Konfidenz
   - die Messwerte mit den Schwellen
   - was das bedeutet und was zu prüfen ist

   Beim Event von T3 zeigt der Hinweis „kurz unterbrochen“, wie oft die Abweichung zwischendurch unter die Schließschwelle fiel.
4. **Anlagen-Cockpit:** T4 wählen.
   - Leistungs-Tacho, Temperaturen gegen Warngrenzen.
   - Gondel-Schema: Die Rotorblätter bzw. das Pitchsystem sind als Befund markiert.
   - Energieverluste nach Ursache, Zeitanteile nach IEC 61400-26 mit Verfügbarkeit, Heatmap der Unterleistung.

   Dann T1: Das Getriebeöl steigt im Temperaturverlauf, ohne dass die Leistung leidet.
5. **Messwerte:** Zeitreihen einer Turbine (Wind, Leistung, Abweichung, Drehzahl, Temperaturen) mit gemeinsamem Zoom und Windrose.
6. **Park-Vergleich:** Energie, Verfügbarkeit und Abweichung aller Anlagen nebeneinander, Heatmap Tag × Turbine.
7. **Turbinen:**
   - Eine neue Turbine anlegen, z. B. Name „T5“, Vorlage T1, Breite `54,0262`, Länge `8,8945`.
   - Nach 1–2 Minuten erscheint sie auf der Karte, und der Simulator liefert Werte.
   - Für eine Turbine ohne Koordinaten über „Position setzen“ nachträglich einen Ort eintragen.
8. **Pipeline:** Der Datenfluss mit dem Status je Stufe. Die fehlerhaften Nachrichten stammen absichtlich vom Simulator (2 %) und liegen mit Fehlergrund in der Dead-Letter-Queue.

Optional: Oben rechts auf das helle Design umschalten.

## Robustheit zeigen

```bash
docker compose stop backend
```

Das Dashboard meldet nach spätestens etwa 15 Sekunden „Daten derzeit nicht verfügbar“ und im Kopf „getrennt“, ohne abzustürzen.

```bash
docker compose start backend
```

Die Seite erholt sich ohne Neuladen.
