#!/usr/bin/env bash
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true ]] || exit 2
export COMPOSE_PROJECT_NAME=qd_smoke_${GITHUB_RUN_ID}
cd "$(dirname "$0")"
export QD_PASSWORD="$(openssl rand -hex 24)"
mkdir -p feeds
cp ../dist/feeds/market.duckdb feeds/
trap 'docker compose logs --tail=20; docker compose down -v' EXIT
docker compose up --build -d
curl -fsS --retry 15 --retry-delay 2 --retry-all-errors http://127.0.0.1:8050/health
curl -fsS http://127.0.0.1:8050/returns/SPY | python -c 'import json,sys; assert len(json.load(sys.stdin))==252'
curl -fsS --retry 15 --retry-delay 2 --retry-all-errors http://127.0.0.1:3000/api/dashboards/uid/quantdesk -o /tmp/dashboard.json
for attempt in {1..20}; do
  if curl -fsS 'http://127.0.0.1:9090/api/v1/query?query=qd_bars' | grep -q '__name__'; then exit 0; fi
  sleep 2
done
exit 1
