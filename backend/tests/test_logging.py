import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

MARKER = "ZZUNIQUEMARKERZZ"


def test_logs_have_scan_id_but_not_cv_text(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    client = TestClient(create_app(Settings(data_dir=tmp_path)))
    cv = f"Jane Doe\njane@example.com\nSkills: Python, SQL {MARKER}\n" * 10
    job = ("We need a Python and SQL engineer with strong communication. " * 5) + MARKER[::-1]
    with caplog.at_level(logging.DEBUG):
        r = client.post("/api/v1/resumes", data={"name": "cv", "text": cv})
        assert r.status_code == 201, r.text
        s = client.post("/api/v1/scans", json={"resume_id": r.json()["id"], "job_text": job})
        assert s.status_code == 201, s.text
    scan_id = s.json()["id"]
    text = "\n".join(rec.getMessage() for rec in caplog.records)
    assert MARKER not in text
    assert MARKER[::-1] not in text
    assert f"scan_id={scan_id}" in text
    assert "POST /api/v1/scans 201" in text
