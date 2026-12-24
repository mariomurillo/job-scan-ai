"""Helpers for the full rewrite flow over the HTTP API (synthetic corpus only)."""

import sys
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parents[1] / "rewrite"))

from corpus import Case  # noqa: E402

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

P = "/api/v1"


def make_client(tmp_path: Path) -> TestClient:
    app = create_app(Settings(data_dir=tmp_path / "data"))
    return TestClient(app, base_url="http://localhost")


def scan_case(c: TestClient, case: Case) -> str:
    if case.data is not None:
        files = {"file": (case.filename or "cv.bin", case.data)}
        r = c.post(f"{P}/resumes", files=files)
    else:
        r = c.post(f"{P}/resumes", data={"text": case.text})
    assert r.status_code == 201, r.text
    s = c.post(f"{P}/scans", json={"resume_id": r.json()["id"], "job_text": case.jd})
    assert s.status_code == 201, s.text
    return str(s.json()["id"])


def create(c: TestClient, sid: str, **body: Any) -> dict[str, Any]:
    r = c.post(f"{P}/scans/{sid}/rewrite", json=body)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def decide(c: TestClient, rid: str, **body: Any) -> dict[str, Any]:
    r = c.patch(f"{P}/rewrites/{rid}", json=body)
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def export(c: TestClient, rid: str, fmt: str):  # type: ignore[no-untyped-def]
    return c.post(f"{P}/rewrites/{rid}/export", params={"format": fmt})
