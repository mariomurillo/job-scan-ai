"""Plan 19d: promotion never changes the scan (parsing, checks, scoring, nlp untouched).

The snapshot holds a sha256 of the full ScanReport (minus ids and timestamps) for every new and
existing corpus case. It was generated from the scan code as it was before plan 19, which the
generator plan does not touch. Regenerate ONLY if a scan change is intended:
`UPDATE_SCAN_SNAPSHOT=1 pytest tests/rewrite/test_promoted_no_scan_change.py`.
"""

import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from corpus import CASES
from promote_corpus_helpers import FORMATS, JOB, NEGATIVES, POSITIVES, parse

from app.parsing import parse_resume
from app.scoring.weights import ENGINE_VERSION
from app.services.scan_service import _build_report

SNAP = Path(__file__).parent / "corpus" / "scan_snapshot_19.json"
BACKEND = Path(__file__).parents[2]


def _digest(doc) -> str:  # type: ignore[no-untyped-def]
    rep = _build_report(
        scan_id="s", created_at=datetime(2026, 1, 1, tzinfo=UTC), resume_id="r", resume=doc,
        job=JOB, excluded=set(), status="saved", parent_scan_id=None, job_title=None, company=None,
    )  # fmt: skip
    blob = json.dumps(rep.model_dump(mode="json"), sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()


def _docs() -> dict[str, object]:
    out: dict[str, object] = {}
    for item in [*POSITIVES, *NEGATIVES]:
        for f in FORMATS:
            out[f"{item.id}-{f}"] = parse(f, item.text)
    for c in CASES:
        out[f"corpus-{c.id}"] = parse_resume(c.data, c.filename, c.text)
    return out


def test_scan_reports_identical_to_snapshot() -> None:
    got = {k: _digest(v) for k, v in _docs().items()}
    if os.environ.get("UPDATE_SCAN_SNAPSHOT"):
        SNAP.write_text(json.dumps(got, indent=1, sort_keys=True) + "\n")
    want = json.loads(SNAP.read_text())
    assert got == want


def test_scan_does_not_import_the_generator() -> None:
    code = (
        "import sys; import app.services.scan_service, app.parsing, app.checks, app.scoring;"
        "print(any(m == 'app.rewrite' or m.startswith('app.rewrite.') for m in sys.modules))"
    )
    out = subprocess.run(
        [sys.executable, "-I", "-c", code], cwd=BACKEND, capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": str(BACKEND)}, check=True,
    )  # fmt: skip
    assert out.stdout.strip() == "False"


def test_engine_version_unchanged() -> None:
    assert ENGINE_VERSION == "1.1.0"


@pytest.mark.parametrize("fmt", FORMATS)
def test_building_a_model_does_not_mutate_the_document(fmt: str) -> None:
    from app.rewrite import build_resume_model

    doc = parse(fmt, POSITIVES[1].text)
    before = _digest(doc)
    build_resume_model(doc)
    assert _digest(doc) == before
