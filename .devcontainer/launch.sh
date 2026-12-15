#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python=research/.venv/bin/python
log="$HOME/quantdesk.log"
if [[ ! -x "$python" ]]; then
    bash start.sh --build-only
fi
if ! curl -fs --max-time 2 http://127.0.0.1:8010/api/health >/dev/null; then
    nohup "$python" -u research/app.py </dev/null >"$log" 2>&1 &
    pid=$!
    for attempt in {1..45}; do
        if ! kill -0 "$pid" 2>/dev/null; then
            tail -40 "$log"
            exit 1
        fi
        if curl -fs --max-time 2 http://127.0.0.1:8010/api/health >/dev/null; then
            break
        fi
        sleep 1
    done
fi
"$python" .devcontainer/smoke.py || { tail -40 "$log" || true; exit 1; }
echo 'QuantDesk ready. Open port 8010 in the Ports panel.'
