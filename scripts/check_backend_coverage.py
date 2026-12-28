"""Check per-package and global coverage thresholds from backend/coverage.json."""

import json
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "backend" / "coverage.json"
GLOBAL_MIN = 85.0
PACKAGES = {"app/scoring": 90.0, "app/checks": 90.0, "app/nlp": 90.0}


def pct(files: dict[str, dict]) -> float:
    stmts = sum(f["summary"]["num_statements"] for f in files.values())
    covered = sum(f["summary"]["covered_lines"] for f in files.values())
    return 100.0 if stmts == 0 else 100.0 * covered / stmts


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DATA
    files = json.loads(path.read_text())["files"]
    ok = True
    total = pct(files)
    print(f"app global: {total:.1f}% (min {GLOBAL_MIN})")
    ok &= total >= GLOBAL_MIN
    for pkg, minimum in PACKAGES.items():
        sub = {k: v for k, v in files.items() if k.startswith(pkg + "/")}
        value = pct(sub)
        print(f"{pkg}: {value:.1f}% (min {minimum})")
        ok &= bool(sub) and value >= minimum
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
