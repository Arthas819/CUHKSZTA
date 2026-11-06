#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [ -x .venv/bin/python ]; then
  exec .venv/bin/python run_cuhkszta.py "$@"
fi
exec python3 run_cuhkszta.py "$@"
