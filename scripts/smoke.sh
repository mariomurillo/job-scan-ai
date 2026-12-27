#!/usr/bin/env bash
# Smoke test against docker compose: create resume + scan, restart, check persistence.
set -euo pipefail
cd "$(dirname "$0")/.."

PORT="${BACKEND_PORT:-8000}"
API="http://127.0.0.1:$PORT/api/v1"

wait_health() {
  for _ in $(seq 1 60); do
    curl -fsS "$API/health" >/dev/null 2>&1 && return 0
    sleep 1
  done
  echo "FAIL: backend did not become healthy" >&2
  return 1
}

tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
if [ "${SMOKE_NO_BUILD:-0}" = "1" ]; then
  docker compose up -d
else
  docker compose up --build -d
fi
wait_health

resume_text="Jane Doe. jane@example.com. 555-123-4567. Senior software engineer with eight years of experience. Skills: Python, SQL, Docker, FastAPI, project management. Experience: Acme Corp, Senior Engineer 2018-2024. Built APIs and data pipelines. Education: BSc Computer Science."
job_text="We are hiring a software engineer with strong Python, SQL and Docker experience. You will build APIs with FastAPI, manage projects, and communicate with stakeholders across teams. Experience with data pipelines is a plus."

resume_id=$(curl -fsS -X POST "$API/resumes" --data-urlencode "text=$resume_text" | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')

body=$(python3 -c 'import json,sys; print(json.dumps({"resume_id": sys.argv[1], "job_text": sys.argv[2]}))' "$resume_id" "$job_text")
code=$(curl -sS -o "$tmp" -w '%{http_code}' -X POST "$API/scans" -H 'Content-Type: application/json' -d "$body")
[ "$code" = "201" ] || { echo "FAIL: POST /scans returned $code" >&2; cat "$tmp" >&2; exit 1; }
python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); assert isinstance(r["match_rate"], int), r["match_rate"]' "$tmp"
rm -f "$tmp"

code=$(curl -sS -o "$tmp" -w '%{http_code}' "$API/settings/llm")
[ "$code" = "200" ] || { echo "FAIL: GET /settings/llm returned $code" >&2; exit 1; }
python3 - "$tmp" <<'PY'
import os, sys
body = open(sys.argv[1]).read()
for k, v in os.environ.items():
    if k.startswith("RESUMATCH_") and k.endswith("_API_KEY") and v and v in body:
        sys.exit("FAIL: settings response contains a key value")
PY

docker compose restart
wait_health
total=$(curl -fsS "$API/scans" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)["items"]))')
[ "$total" -ge 1 ] || { echo "FAIL: expected scans after restart, got $total" >&2; exit 1; }
echo "OK: smoke test passed ($total scan(s) after restart)"
