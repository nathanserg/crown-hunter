#!/bin/bash
# Runs on the server, called by deploy.sh: builds and starts the new version. Run it again
# after changing /opt/crown-hunter/.env.
set -euo pipefail
cd /opt/crown-hunter/app
port=8080
name=$(sudo tailscale status --json | python3 -c 'import json, sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')
export APP_URL="http://$name:$port"
if [ -f ../.env ]; then
    chmod 600 ../.env
    sed -i 's/\r$//' ../.env # Windows line endings
fi
sudo --preserve-env=APP_URL docker compose build
sudo --preserve-env=APP_URL docker compose up -d --wait
sudo tailscale serve --bg --http=$port http://127.0.0.1:8001
sudo docker image prune -f >/dev/null
sudo --preserve-env=APP_URL docker compose ps
echo "CrownHunter: $APP_URL"
[ -f ../.env ] || echo "The Strava keys are missing: copy backend/.env to /opt/crown-hunter/.env, then run this again"
