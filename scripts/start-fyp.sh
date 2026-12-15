#!/usr/bin/env bash
set -e

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

echo "Starting StockSense Python ML service (port 8000)..."
(cd "$ROOT_DIR/Stock_Sense-Backend/services/python-ml" && .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000) &
PY_PID=$!

echo "Starting StockSense Express API (port 4000)..."
(cd "$ROOT_DIR/Stock_Sense-Backend/services/express-api" && npm run dev) &
EXP_PID=$!

echo "Starting StockSense Next.js Frontend (port 3000)..."
(cd "$ROOT_DIR/Stock_Sense-Frontend" && npm run dev) &
NEXT_PID=$!

trap 'kill $PY_PID $EXP_PID $NEXT_PID 2>/dev/null || true' EXIT
echo "All services launched. Open http://localhost:3000 (Ctrl+C to stop)."
wait

