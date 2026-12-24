#!/usr/bin/env bash
# Run backend (8000) and frontend (5173) natively; stop both on exit.
set -euo pipefail
cd "$(dirname "$0")/.."

port_in_use() {
  (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null
}

for p in 8000 5173; do
  if port_in_use "$p"; then
    echo "Error: port $p is already in use. Stop the process using it (or 'make docker-down') and retry." >&2
    exit 1
  fi
done

if [ ! -x backend/.venv/bin/uvicorn ]; then
  echo "Error: backend/.venv not found. Run 'make setup' first." >&2
  exit 1
fi

# Load .env (API keys, optional overrides) into the environment of both processes.
if [ -f .env ]; then set -a; . ./.env; set +a; fi

pids=()
cleanup() {
  trap - EXIT INT TERM
  for pid in "${pids[@]}"; do
    kill "$pid" 2>/dev/null || true
  done
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

(cd backend && exec .venv/bin/uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --reload) &
pids+=($!)
(cd frontend && exec npm run dev) &
pids+=($!)

# Exit as soon as either process ends.
while kill -0 "${pids[0]}" 2>/dev/null && kill -0 "${pids[1]}" 2>/dev/null; do
  sleep 1
done
