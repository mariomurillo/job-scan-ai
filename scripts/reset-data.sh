#!/usr/bin/env bash
# Delete everything in data/ after confirmation. Set YES=1 to skip the prompt.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ "${YES:-}" != "1" ]; then
  read -r -p "This deletes ALL data in ./data (scans, resumes, uploads). Type 'yes' to continue: " ans
  [ "$ans" = "yes" ] || { echo "Aborted."; exit 1; }
fi
mkdir -p data
find data -mindepth 1 ! -name .gitkeep -delete
echo "data/ cleared."
