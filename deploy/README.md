# WindMon auf AWS Lightsail

Ein einzelner Server, auf dem der komplette Stack wie lokal mit Docker Compose läuft. Davor
sitzt **Caddy**, der automatisch ein HTTPS-Zertifikat holt. Gedacht für eine Demo für wenige
Personen (Dozent, Freunde), nicht für den Dauerbetrieb.

```
Browser ──HTTPS──▶ Caddy (:443) ──▶ Nginx-Gateway ──▶ Dashboard / API ──▶ Postgres …
```

Von außen erreichbar sind nur die Ports 80 und 443. Gateway (8080) und RabbitMQ-Verwaltung
(15672) hören auf dem Server nur auf `127.0.0.1`.

## Kosten (ungefähr, vor dem Anlegen im AWS-Preisrechner prüfen)

| Plan | Reicht für | ca. pro Monat |
|---|---|---|
| **4 GB RAM, 2 vCPU** (empfohlen) | den ganzen Stack inkl. Bauen der Images | ~24 $ |
| 2 GB RAM | nur knapp, Bauen dauert lange (Swap) | ~12 $ |

Statische IP ist kostenlos, **solange sie an einer Instanz hängt**.

**Vorher in der AWS-Konsole:**
1. *Billing → Credits*: Gilt das Guthaben für Lightsail, und bis wann?
2. *Billing → Budgets*: Budget-Alarm anlegen, z. B. bei 20 $. Dann kommt eine Mail, bevor es
   teuer wird.

## 1. Server anlegen (Lightsail-Konsole)

1. <https://lightsail.aws.amazon.com> → **Create instance**
2. Region: **Frankfurt (eu-central-1)**
3. Plattform **Linux/Unix**, Blueprint **OS Only → Ubuntu 24.04 LTS**
4. Plan mit **öffentlicher IPv4-Adresse** (nicht „IPv6-only“), **4 GB RAM**
5. Name z. B. `windmon` → **Create instance**
6. **Networking → Create static IP** → an `windmon` anhängen
7. Instanz öffnen → **Networking → IPv4 Firewall → Add rule → HTTPS (443)**.
   SSH (22) und HTTP (80) sind schon offen. HTTP braucht Caddy für das Zertifikat.

## 2. Code auf den Server holen

Instanz öffnen → **Connect using SSH** (Terminal im Browser). Das Repository ist privat,
deshalb bekommt der Server einen eigenen, nur lesenden Schlüssel (Deploy Key):

```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519 -C windmon-server
cat ~/.ssh/id_ed25519.pub
```

Die ausgegebene Zeile kopieren → GitHub → Repository **windmon → Settings → Deploy keys →
Add deploy key**, Titel `lightsail`, **„Allow write access“ nicht ankreuzen** → Add key.

```bash
git clone git@github.com:Ramez147/windmon.git
cd windmon
```

(Die Frage nach dem Fingerprint von github.com mit `yes` bestätigen.)

## 3. Docker einrichten

```bash
bash deploy/setup-server.sh
exit
```

Danach neu verbinden (**Connect using SSH**), damit `docker` ohne `sudo` funktioniert.

## 4. Konfiguration erzeugen

```bash
cd windmon
bash deploy/make-env.sh
```

Das Skript erzeugt eine `.env` mit neuen Passwörtern und zeigt **Adresse, Benutzername und
Passwort** an. Diese Angaben aufschreiben. Ohne eigene Domain ist die Adresse
`https://<statische-IP>.sslip.io` (ein kostenloser DNS-Name, der auf die IP zeigt).

Mit eigener Domain: zuerst beim Domain-Anbieter einen A-Eintrag auf die statische IP setzen,
dann `bash deploy/make-env.sh windmon.meine-domain.de`.

## 5. Starten

```bash
docker compose up -d --build --wait
```

Beim ersten Mal werden die Images gebaut (mehrere Minuten). Danach erzeugt der Simulator die
Daten der letzten 8 Tage; bis dahin zeigt das Dashboard „Backfill läuft“. Den Fortschritt
siehst du mit `docker compose logs -f simulator ingestion` (Ende mit Strg+C).

Jetzt die Adresse im Browser öffnen und mit Benutzername und Passwort anmelden. Diese drei
Angaben an Dozent und Freunde schicken.

## Betrieb

| Aufgabe | Befehl (im Ordner `windmon`) |
|---|---|
| Zustand aller Dienste | `docker compose ps` |
| Logs (z. B. Zertifikat) | `docker compose logs -f caddy` |
| Neue Version einspielen | `git pull && docker compose up -d --build --wait` |
| Passwort ändern | in `.env` `DASHBOARD_LOGIN_PASSWORD=…` setzen, dann `docker compose up -d dashboard` |
| Alles anhalten (Daten bleiben) | `docker compose stop` |
| Wieder starten | `docker compose up -d --wait` |

Der Server startet die Dienste nach einem Neustart von selbst (`restart: unless-stopped`).

**CPU im Blick behalten:** Lightsail-Pläne haben eine Grund-CPU-Leistung plus „Burst“. Unter
*Metrics → CPU burst capacity* siehst du, ob das Guthaben dauerhaft sinkt. Läuft es leer,
wird der Server langsam.

**RabbitMQ-Verwaltung** (nur bei Bedarf): Sie ist nur auf dem Server selbst erreichbar. Vom
eigenen Rechner aus per SSH-Tunnel mit dem Lightsail-Schlüssel
(*Account → SSH keys → Download*):

```bash
ssh -i LightsailDefaultKey.pem -L 15672:localhost:15672 ubuntu@<statische-IP>
```

Dann <http://localhost:15672> öffnen (Benutzer und Passwort aus der `.env` auf dem Server).

## Sicherheit

- Die Anmeldung schützt nur die Oberfläche. **Die API unter `/api/` ist offen**: Wer die
  Adresse kennt, kann Daten lesen und z. B. Turbinen anlegen. Adresse nur an die Leute geben,
  die sie brauchen.
- Die `.env` enthält alle Passwörter. Sie bleibt auf dem Server und wird nicht committet.

## Beenden, damit nichts mehr kostet

1. Lightsail → Instanz `windmon` → **Delete**
2. **Networking → statische IP → Delete**. Eine nicht angehängte statische IP kostet Geld.
3. Snapshots, falls angelegt, ebenfalls löschen.
4. GitHub → Settings → Deploy keys → `lightsail` entfernen.

## Wenn etwas nicht klappt

- **Kein Zertifikat / Seite lädt nicht:** Sind 80 und 443 in der Lightsail-Firewall offen?
  Zeigt die Domain auf die statische IP? `docker compose logs caddy` zeigt den Grund.
- **„Ungültige Anfrage“ bei der Anmeldung:** Die Seite über genau die Adresse aus
  `WINDMON_DOMAIN` öffnen, nicht über die nackte IP.
- **Bauen bricht ab (zu wenig Speicher):** Läuft der Swap? `swapon --show`. Sonst den Plan
  auf 4 GB vergrößern.
