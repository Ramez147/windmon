# WindMon

Transparentes, erklärbares Underperformance-Monitoring für Windkraftanlagen, betrieben ausschließlich mit **simulierten** SCADA-Daten. Die vollständige Anleitung (Start, Architektur, Konfiguration, Tests, Troubleshooting) folgt in M8; Details stehen bis dahin in `SPEC.md`.

## Schnellstart

```bash
cp .env.example .env
docker compose up --build
```

## Laufzeit und Docker-Ressourcen

Beim Start erzeugt der Simulator einen Backfill von 8 Tagen (~277.000 Nachrichten). Bis alle Bins aggregiert und analysiert sind, vergehen ab Simulator-Start **etwa 3–5 Minuten**. Das ist ein Richtwert und hängt stark von den Ressourcen der Docker-VM ab; bei ausgelasteter VM wurden auch über 8 Minuten gemessen.

Empfohlen: **4 CPUs und 6 GB RAM** für Docker (Docker Desktop → Settings → Resources bzw. `.wslconfig` unter WSL2).
