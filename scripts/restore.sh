#!/usr/bin/env bash
# Restore data/ from a backup archive. Usage: scripts/restore.sh backups/<file>.tar.gz
set -euo pipefail
cd "$(dirname "$0")/.."

file="${1:-}"
[ -n "$file" ] && [ -f "$file" ] || { echo "Usage: $0 <backup.tar.gz> (e.g. make restore FILE=backups/x.tar.gz)" >&2; exit 1; }

if curl -fsS --max-time 2 http://127.0.0.1:"${BACKEND_PORT:-8000}"/api/v1/health >/dev/null 2>&1; then
  echo "Error: the backend is running. Stop it first (make docker-down) and retry." >&2
  exit 1
fi

if [ -d data ] && [ -n "$(ls -A data 2>/dev/null | grep -v '^.gitkeep$' || true)" ]; then
  mkdir -p backups
  safety="backups/pre-restore-$(date +%Y%m%d-%H%M%S).tar.gz"
  tar -czf "$safety" -C . data
  echo "Current data saved to $safety"
fi

staging=$(mktemp -d)
trap 'rm -rf "$staging"' EXIT
tar -xzf "$file" -C "$staging"
[ -f "$staging/data/jobscan.db" ] || { echo "Error: archive has no data/jobscan.db" >&2; exit 1; }

mkdir -p data
find data -mindepth 1 ! -name .gitkeep -delete 2>/dev/null || true
cp -a "$staging/data/." data/
echo "Restored from $file"
