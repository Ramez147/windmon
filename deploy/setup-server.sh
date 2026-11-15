#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu server (22.04 / 24.04) for WindMon, see deploy/README.md:
# Docker Engine + Compose plugin from Docker's apt repository, log rotation, 2 GB swap
# (image builds need more than 4 GB RAM at peak), docker group for the current user.
# Safe to run again: every step checks whether it is already done.
set -euo pipefail

if ! command -v docker >/dev/null 2>&1; then
  echo "==> Docker installieren"
  sudo apt-get update
  sudo apt-get install -y ca-certificates curl git
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  sudo chmod a+r /etc/apt/keyrings/docker.asc
  codename="$(. /etc/os-release && echo "$VERSION_CODENAME")"
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${codename} stable" \
    | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi

if [[ ! -f /etc/docker/daemon.json ]]; then
  echo "==> Log-Rotation für Container (max. 3 × 10 MB je Container)"
  echo '{ "log-driver": "json-file", "log-opts": { "max-size": "10m", "max-file": "3" } }' \
    | sudo tee /etc/docker/daemon.json >/dev/null
  sudo systemctl restart docker
fi

if ! swapon --show | grep -q '^/swapfile'; then
  echo "==> 2 GB Swap anlegen"
  sudo fallocate -l 2G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile >/dev/null
  sudo swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

sudo usermod -aG docker "$USER"
sudo systemctl enable --now docker >/dev/null

docker_version="$(sudo docker version --format '{{.Server.Version}}')"
compose_version="$(sudo docker compose version --short)"
echo
echo "Fertig: Docker ${docker_version}, Compose ${compose_version}."
echo "Jetzt einmal abmelden und neu verbinden (oder 'newgrp docker'), damit 'docker' ohne sudo geht."
