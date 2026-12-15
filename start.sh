#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -m venv research/.venv
source research/.venv/bin/activate
make build
if [[ ! -s data/demo.csv ]]; then python scripts/generate.py; fi
cd research
bash build.sh
if [[ ${1:-} == --build-only ]]; then exit 0; fi
echo 'QuantDesk dashboard: http://127.0.0.1:8010/terminal/'
exec python app.py
