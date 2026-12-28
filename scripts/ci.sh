#!/usr/bin/env bash
# Local CI wrapper delegating to scripts/verify_ci.py for parity with GitHub Actions.
set -euo pipefail
cd "$(dirname "$0")/.."

PIPELINE="${1:-fullstack-docker}"
shift || true
exec python3 scripts/verify_ci.py --pipeline "$PIPELINE" --mode local --format text "$@"
