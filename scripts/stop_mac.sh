#!/usr/bin/env bash
set -euo pipefail

if docker ps -a --format '{{.Names}}' | grep -q '^fantasypl$'; then
  docker rm -f fantasypl >/dev/null
  echo "FantasyPL stopped."
else
  echo "FantasyPL is not running."
fi
