#!/usr/bin/env bash
# Create .env for a production server from .env.example, see deploy/README.md:
# fresh database / broker passwords, a session secret, a random dashboard password, the
# public domain and COMPOSE_FILE (so `docker compose ...` includes deploy/docker-compose.prod.yml).
#
# Usage: bash deploy/make-env.sh [domain]
#   Without a domain: <public IPv4>.sslip.io, a free DNS name that resolves to that IP.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -e .env ]]; then
  echo "Es gibt schon eine .env. Erst löschen, wenn wirklich neue Passwörter erzeugt werden sollen" >&2
  echo "(Achtung: die Datenbank behält ihr altes Passwort, solange ihr Volume existiert)." >&2
  exit 1
fi

domain="${1:-}"
if [[ -z "$domain" ]]; then
  ip="$(curl -fsS https://checkip.amazonaws.com | tr -d '[:space:]')"
  if [[ ! "$ip" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    echo "Öffentliche IP nicht ermittelt; Domain bitte angeben: bash deploy/make-env.sh <domain>" >&2
    exit 1
  fi
  domain="${ip}.sslip.io"
fi

set_var() { # replace the KEY=... line of .env
  grep -q "^$1=" .env || { echo "$1 fehlt in .env.example" >&2; exit 1; }
  sed -i "s|^$1=.*|$1=$2|" .env
}

password="$(openssl rand -hex 8)"
cp .env.example .env
chmod 600 .env
set_var POSTGRES_PASSWORD "$(openssl rand -hex 24)"
set_var RABBITMQ_PASSWORD "$(openssl rand -hex 24)"
set_var DASHBOARD_SESSION_SECRET "$(openssl rand -hex 32)"
set_var DASHBOARD_LOGIN_PASSWORD "$password"
set_var WINDMON_DOMAIN "$domain"
cat >>.env <<'EOF'

# --- Server (ergänzt von deploy/make-env.sh) ------------------------------------
# Compose liest damit auch die Server-Ergänzung (Caddy, HTTPS, Ports nur lokal)
COMPOSE_FILE=docker-compose.yml:deploy/docker-compose.prod.yml
EOF

user="$(sed -n 's/^DASHBOARD_LOGIN_USER=//p' .env)"
echo ".env angelegt."
echo
echo "  Adresse:       https://${domain}"
echo "  Benutzername:  ${user}"
echo "  Passwort:      ${password}"
echo
echo "Passwort ändern: DASHBOARD_LOGIN_PASSWORD in .env, dann 'docker compose up -d dashboard'."
