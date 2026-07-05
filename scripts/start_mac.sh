#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -f .env ]; then
  echo ".env not found — copy .env.example to .env and fill in your values first." >&2
  exit 1
fi

if [ "${1:-}" = "--build" ] || ! docker image inspect fantasypl >/dev/null 2>&1; then
  echo "Building FantasyPL image..."
  docker build -t fantasypl .
fi

if docker ps -a --format '{{.Names}}' | grep -q '^fantasypl$'; then
  docker rm -f fantasypl >/dev/null
fi

docker run -d --name fantasypl -v fantasypl-data:/app/db -p 8000:8000 --env-file .env fantasypl

echo "FantasyPL is running at http://localhost:8000"
