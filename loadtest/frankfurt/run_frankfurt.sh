#!/bin/bash
# Frankfurt load test wrapper (docs/designs/frankfurt-loadtest-plan.md). Usage: see run_frankfurt.py.
#   API_ORIGIN=https://ort-loadtest-api.onrender.com LT_DATABASE_URL=... loadtest/frankfurt/run_frankfurt.sh exam 3000
# Runs from <repo>/backend so the scripts can import the app (no .env may exist there: the guard refuses).
# Python: $LT_PYTHON, else backend/venv/bin/python, else python3 (the Render cron job).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
cd "$REPO/backend"
PY="${LT_PYTHON:-}"
if [ -z "$PY" ]; then
  if [ -x venv/bin/python ]; then PY=venv/bin/python; else PY=python3; fi
fi
exec "$PY" "$HERE/run_frankfurt.py" "$@"
