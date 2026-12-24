#!/usr/bin/env bash
# Back up data/ (database + uploads/) to backups/resumatch-YYYYmmdd-HHMMSS.tar.gz
set -euo pipefail
cd "$(dirname "$0")/.."

DB=data/jobscan.db
[ -f "$DB" ] || { echo "Error: $DB not found; nothing to back up." >&2; exit 1; }

stamp=$(date +%Y%m%d-%H%M%S)
mkdir -p backups
staging=$(mktemp -d)
trap 'rm -rf "$staging"' EXIT
mkdir -p "$staging/data"

if command -v sqlite3 >/dev/null 2>&1; then
  sqlite3 "$DB" ".backup '$staging/data/jobscan.db'"
else
  if curl -fsS --max-time 2 http://127.0.0.1:"${BACKEND_PORT:-8000}"/api/v1/health >/dev/null 2>&1; then
    echo "Error: sqlite3 is not installed and the backend is running. Stop the app and retry." >&2
    exit 1
  fi
  cp "$DB" "$staging/data/jobscan.db"
  for ext in -wal -shm; do [ -f "$DB$ext" ] && cp "$DB$ext" "$staging/data/jobscan.db$ext"; done
fi
[ -d data/uploads ] && cp -a data/uploads "$staging/data/uploads"

out="backups/resumatch-$stamp.tar.gz"
tar -czf "$out" -C "$staging" data
echo "Backup written to $out"
