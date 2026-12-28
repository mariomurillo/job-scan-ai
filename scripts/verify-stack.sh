#!/usr/bin/env bash
# Deterministic Docker Compose stack runner with compact output.
# Modes:
#   --isolated       Ephemeral project, named volume (docker-compose.ci.yml), ephemeral ports,
#                    smoke verification, and guaranteed teardown (never touches ./data/jobscan.db).
#   --rebuild        Refresh the live local stack on ports 8000/5173 with lockfile deduplication
#                    and safe port-conflict checks. Pass --kill-uvicorn only when authorized.
# Exit codes: 0=pass, 1=verification/build failure, 2=missing docker prerequisite or conflict.
set -euo pipefail
cd "$(dirname "$0")/.."

MODE=""
KILL_UVICORN=0
NO_BUILD="${SMOKE_NO_BUILD:-0}"

while [ $# -gt 0 ]; do
  case "$1" in
    --isolated) MODE="isolated" ;;
    --rebuild) MODE="rebuild" ;;
    --kill-uvicorn) KILL_UVICORN=1 ;;
    --no-build) NO_BUILD=1 ;;
    *) echo "Usage: $0 (--isolated | --rebuild) [--kill-uvicorn] [--no-build]" >&2; exit 2 ;;
  esac
  shift
done

[ -n "$MODE" ] || { echo "Usage: $0 (--isolated | --rebuild) [--kill-uvicorn] [--no-build]" >&2; exit 2; }

if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  echo "PREREQ_ERROR: docker / docker compose not available in PATH" >&2
  exit 2
fi

export DOCKER_BUILDKIT=1
export COMPOSE_DOCKER_CLI_BUILD=1

RUN_ID="$(date -u +%Y%m%d-%H%M%S)-$$"
mkdir -p .ci-logs
LOG_FILE=".ci-logs/stack-${MODE}-${RUN_ID}.log"
START_TS=$(python3 -c 'import time; print(time.monotonic())')

elapsed() {
  python3 -c 'import sys,time; print(f"{time.monotonic()-float(sys.argv[1]):.1f}")' "$START_TS"
}

pick_free_port() {
  python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); p=s.getsockname()[1]; s.close(); print(p)'
}

if [ "$MODE" = "isolated" ]; then
  export BACKEND_PORT="${BACKEND_PORT:-$(pick_free_port)}"
  export FRONTEND_PORT="${FRONTEND_PORT:-$(pick_free_port)}"
  export COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-resumatch-ci-${RUN_ID}}"
  export SMOKE_COMPOSE_FILES="docker-compose.yml docker-compose.ci.yml"
  export SMOKE_NO_BUILD="$NO_BUILD"

  cleanup() {
    docker compose -f docker-compose.yml -f docker-compose.ci.yml down -v --remove-orphans >>"$LOG_FILE" 2>&1 || true
  }
  trap cleanup EXIT

  if bash scripts/smoke.sh >"$LOG_FILE" 2>&1; then
    summary=$(grep -E '^OK:' "$LOG_FILE" | tail -n 1 || echo "OK: isolated stack smoke passed")
    echo "STACK [isolated] PASS ($(elapsed)s) backend=:${BACKEND_PORT} frontend=:${FRONTEND_PORT}"
    echo "  $summary"
    exit 0
  else
    rc=$?
    echo "STACK [isolated] FAIL ($(elapsed)s) rc=$rc log=$LOG_FILE"
    tail -n 30 "$LOG_FILE" | sed 's/^/  | /'
    exit 1
  fi
fi

# --rebuild mode (live local stack on default ports)
LOCK_DIR="/tmp/resumatch-docker-rebuild.lock"
if ! mkdir "$LOCK_DIR" 2>/dev/null; then
  echo "PREREQ_ERROR: another docker rebuild is already running ($LOCK_DIR)" >&2
  exit 2
fi
trap 'rmdir "$LOCK_DIR" 2>/dev/null || true' EXIT

PORT="${BACKEND_PORT:-8000}"
FE_PORT="${FRONTEND_PORT:-5173}"

# Check for native uvicorn or other non-Docker process on port 8000
if command -v lsof >/dev/null 2>&1; then
  listeners=$(lsof -nP -iTCP:"$PORT" -sTCP:LISTEN 2>/dev/null | awk 'NR>1 {print $1":"$2}' | sort -u || true)
  if [ -n "$listeners" ]; then
    non_docker=$(echo "$listeners" | grep -viE '^(com\.docke|docker|vpnkit|OrbStack|limactl)' || true)
    if [ -n "$non_docker" ]; then
      if echo "$non_docker" | grep -qiE 'python|uvicorn'; then
        if [ "$KILL_UVICORN" = "1" ]; then
          pkill -f uvicorn 2>/dev/null || true
          sleep 1
        else
          echo "PREREQ_ERROR: port $PORT is bound by native process ($non_docker). Re-run with --kill-uvicorn or stop it first." >&2
          exit 2
        fi
      else
        echo "PREREQ_ERROR: port $PORT is bound by unrelated process ($non_docker)." >&2
        exit 2
      fi
    fi
  fi
fi

mkdir -p ./data
if [ ! -w ./data ]; then
  echo "PREREQ_ERROR: ./data is not writable" >&2
  exit 2
fi

if ! docker compose up -d --build --force-recreate >"$LOG_FILE" 2>&1; then
  echo "STACK [rebuild] FAIL ($(elapsed)s) step=compose-up log=$LOG_FILE"
  tail -n 35 "$LOG_FILE" | sed 's/^/  | /'
  exit 1
fi

health_ok=0
for _ in $(seq 1 45); do
  if curl -fsS "http://127.0.0.1:${PORT}/api/v1/health" >"$LOG_FILE.health" 2>/dev/null; then
    health_ok=1
    break
  fi
  sleep 1
done

fe_ok=0
if [ "$health_ok" = "1" ]; then
  for _ in $(seq 1 20); do
    if curl -fsSI "http://127.0.0.1:${FE_PORT}" >/dev/null 2>&1; then
      fe_ok=1
      break
    fi
    sleep 1
  done
fi

if [ "$health_ok" = "1" ] && [ "$fe_ok" = "1" ]; then
  health_json=$(cat "$LOG_FILE.health" 2>/dev/null || echo '{"status":"ok"}')
  rm -f "$LOG_FILE.health"
  echo "STACK [rebuild] PASS ($(elapsed)s) backend=:${PORT} frontend=:${FE_PORT}"
  echo "  health=$health_json"
  exit 0
fi

rm -f "$LOG_FILE.health"
{
  echo "=== docker compose ps ==="
  docker compose ps || true
  echo "=== docker compose logs --tail=50 ==="
  docker compose logs --tail=50 --no-color backend frontend || true
} >>"$LOG_FILE" 2>&1
echo "STACK [rebuild] FAIL ($(elapsed)s) health_ok=$health_ok fe_ok=$fe_ok log=$LOG_FILE"
tail -n 35 "$LOG_FILE" | sed 's/^/  | /'
exit 1
