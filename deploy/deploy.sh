#!/bin/bash
# Builds the web app here, sends the code to the server and (re)starts CrownHunter there.
# Run from Git Bash: bash deploy/deploy.sh
# Only the files listed below are sent, so never the Strava keys or the database.
set -euo pipefail
cd "$(dirname "$0")/.."
server="${CROWN_SERVER:-nathan@192.168.1.74}"
(cd frontend && npm run build)
tar --exclude=__pycache__ -czf - Dockerfile .dockerignore compose.yaml deploy \
    backend/app backend/pyproject.toml backend/uv.lock frontend/build |
    ssh "$server" 'set -e
        sudo install -d -o 1000 -g 1000 -m 700 /opt/crown-hunter /opt/crown-hunter/data
        rm -rf /opt/crown-hunter/app.new && mkdir /opt/crown-hunter/app.new
        tar -xzf - -C /opt/crown-hunter/app.new
        rm -rf /opt/crown-hunter/app && mv /opt/crown-hunter/app.new /opt/crown-hunter/app'
ssh "$server" 'bash /opt/crown-hunter/app/deploy/install.sh'
