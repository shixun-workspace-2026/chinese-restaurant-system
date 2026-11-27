#!/bin/sh
set -eu
if [ "$DEMO_MODE" = "1" ]; then
  python -m app.bootstrap
fi
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
