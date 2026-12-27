#!/usr/bin/env bash
# Local CI: lint, typecheck, unit + golden tests with coverage thresholds, build, e2e.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== backend =="
(
  cd backend
  .venv/bin/ruff check .
  .venv/bin/ruff format --check .
  .venv/bin/mypy app
  .venv/bin/pytest --cov=app --cov-report=term --cov-report=json:coverage.json
  .venv/bin/python ../scripts/check_backend_coverage.py
)

echo "== frontend =="
(
  cd frontend
  npm run lint
  npm run typecheck
  npm test -- --coverage
  npm run build
)

echo "== e2e =="
(
  cd e2e
  npm ci
  npx playwright install chromium
  npx playwright test
)

echo "== context =="
backend/.venv/bin/python scripts/build_context_index.py --check --warn-only

echo "CI OK"
