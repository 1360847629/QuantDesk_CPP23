#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export QD_UID="$(id -u)" QD_GID="$(id -g)" QD_DIR="$(mktemp -d)"
export COMPOSE_PROJECT_NAME="qdtest_$$"
token=$(python setup_user.py verifier auditor)
trap 'docker compose down --timeout 3' EXIT
docker compose up --build -d
health() {
  curl -fsS --retry 12 --retry-delay 1 --retry-all-errors -H "Authorization: Bearer $token" http://127.0.0.1:8060/health
}
health
for role in primary standby; do
  docker compose stop -t 2 "$role"
  since=$(date +%s)
  sleep 5
  python -c 'import sqlite3,sys; assert sqlite3.connect(sys.argv[1]).execute("select ts from heartbeat").fetchone()[0] > float(sys.argv[2])+2' "$QD_DIR/state/orders.sqlite" "$since"
  health
  docker compose start "$role"
done
