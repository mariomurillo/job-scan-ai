#!/usr/bin/env bash
# Smoke test against docker compose: create resume + scan, verify frontend & key hygiene,
# restart, and verify exact scan_id persistence.
set -euo pipefail
cd "$(dirname "$0")/.."

PORT="${BACKEND_PORT:-8000}"
FE_PORT="${FRONTEND_PORT:-5173}"
API="http://127.0.0.1:$PORT/api/v1"
FE_URL="http://127.0.0.1:$FE_PORT"

# Allow caller (e.g. scripts/verify-stack.sh --isolated) to supply -f overrides.
COMPOSE_CMD=(docker compose)
if [ -n "${SMOKE_COMPOSE_FILES:-}" ]; then
  # Space-separated compose file paths
  for f in $SMOKE_COMPOSE_FILES; do
    COMPOSE_CMD+=(-f "$f")
  done
fi

wait_health() {
  for _ in $(seq 1 60); do
    curl -fsS "$API/health" >/dev/null 2>&1 && return 0
    sleep 1
  done
  echo "FAIL: backend did not become healthy on $API/health" >&2
  "${COMPOSE_CMD[@]}" ps >&2 || true
  "${COMPOSE_CMD[@]}" logs --tail=40 --no-color backend >&2 || true
  return 1
}

wait_frontend() {
  for _ in $(seq 1 30); do
    curl -fsSI "$FE_URL" >/dev/null 2>&1 && return 0
    sleep 1
  done
  echo "FAIL: frontend did not respond HTTP 200 on $FE_URL" >&2
  "${COMPOSE_CMD[@]}" ps >&2 || true
  "${COMPOSE_CMD[@]}" logs --tail=40 --no-color frontend >&2 || true
  return 1
}

tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT

if [ "${SMOKE_NO_BUILD:-0}" = "1" ]; then
  "${COMPOSE_CMD[@]}" up -d
else
  "${COMPOSE_CMD[@]}" up --build -d
fi
wait_health
wait_frontend

resume_text="Jane Doe. jane@example.com. 555-123-4567. Senior software engineer with eight years of experience. Skills: Python, SQL, Docker, FastAPI, project management. Experience: Acme Corp, Senior Engineer 2018-2024. Built APIs and data pipelines. Education: BSc Computer Science."
job_text="We are hiring a software engineer with strong Python, SQL and Docker experience. You will build APIs with FastAPI, manage projects, and communicate with stakeholders across teams. Experience with data pipelines is a plus."

resume_id=$(curl -fsS -X POST "$API/resumes" --data-urlencode "text=$resume_text" | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')

body=$(python3 -c 'import json,sys; print(json.dumps({"resume_id": sys.argv[1], "job_text": sys.argv[2]}))' "$resume_id" "$job_text")
code=$(curl -sS -o "$tmp" -w '%{http_code}' -X POST "$API/scans" -H 'Content-Type: application/json' -d "$body")
[ "$code" = "201" ] || { echo "FAIL: POST /scans returned $code" >&2; cat "$tmp" >&2; exit 1; }
scan_id=$(python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); assert isinstance(r["match_rate"], int), r["match_rate"]; print(r["id"])' "$tmp")

code=$(curl -sS -o "$tmp" -w '%{http_code}' "$API/settings/llm")
[ "$code" = "200" ] || { echo "FAIL: GET /settings/llm returned $code" >&2; exit 1; }
container_env=$("${COMPOSE_CMD[@]}" exec -T backend env 2>/dev/null || true)
CONTAINER_ENV="$container_env" python3 - "$tmp" <<'PY'
import os, sys

body = open(sys.argv[1]).read()
pairs = dict(os.environ)
for line in os.environ.get("CONTAINER_ENV", "").splitlines():
    if "=" in line:
        k, v = line.split("=", 1)
        pairs[k] = v

for k, v in pairs.items():
    if k.startswith("RESUMATCH_") and k.endswith("_API_KEY") and v and v in body:
        sys.exit(f"FAIL: settings response contains secret value for {k}")
PY

"${COMPOSE_CMD[@]}" restart
wait_health
wait_frontend
curl -fsS "$API/scans" | python3 -c '
import json, sys
target = sys.argv[1]
items = json.load(sys.stdin)["items"]
ids = [i["id"] for i in items]
assert target in ids, f"scan_id {target} missing after restart (found {len(ids)} scans)"
print(f"OK: smoke test passed (scan_id={target} persisted across restart, frontend HTTP 200)")
' "$scan_id"
