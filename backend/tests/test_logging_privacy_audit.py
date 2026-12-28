import logging
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import LlmJdCache
from app.main import create_app


@pytest.mark.parametrize("level", [logging.INFO, logging.DEBUG])
def test_scan_cache_read_failure_logs_safely_and_falls_back_to_extractor(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    level: int,
) -> None:
    from app.services import scan_service

    markers = (
        "PRIVATE_SCAN_CV_MARKER",
        "PRIVATE_SCAN_JOB_MARKER",
        "PRIVATE_SCAN_MODEL_MARKER",
        "PRIVATE_SCAN_CACHE_ERROR_MARKER",
    )
    app = create_app(Settings(data_dir=tmp_path))

    class Extractor:
        name = "openai"

        def extract(self, text: str, timeout: float):
            return []

    monkeypatch.setattr(
        scan_service,
        "resolve",
        lambda *args, **kwargs: SimpleNamespace(
            provider="openai", model=markers[2], usable=True, is_remote=True
        ),
    )
    monkeypatch.setattr(scan_service, "get_extractor", lambda resolved: Extractor())

    original_get = Session.get
    cache_read_attempted = False

    def fail_first_cache_read(self, entity, ident, *args, **kwargs):
        nonlocal cache_read_attempted
        if entity is LlmJdCache and not cache_read_attempted:
            cache_read_attempted = True
            raise RuntimeError(markers[3])
        return original_get(self, entity, ident, *args, **kwargs)

    monkeypatch.setattr(Session, "get", fail_first_cache_read)
    client = TestClient(app)
    with caplog.at_level(level):
        resume = client.post(
            "/api/v1/resumes",
            data={
                "name": "cv",
                "text": (f"Python developer with SQL experience {markers[0]}. " * 10),
            },
        )
        assert resume.status_code == 201, resume.text
        response = client.post(
            "/api/v1/scans",
            json={
                "resume_id": resume.json()["id"],
                "job_text": (f"Seeking Python skills and SQL experience {markers[1]}. " * 5),
            },
        )

    assert response.status_code == 201, response.text
    assert cache_read_attempted
    scan_logs = "\n".join(
        record.getMessage() for record in caplog.records if record.name.startswith("resumatch")
    )
    assert "stage=cache_read outcome=failed error=cache" in scan_logs
    assert "stage=extract outcome=success provider=openai" in scan_logs
    assert "stage=complete outcome=success" in scan_logs
    assert all(marker not in scan_logs for marker in markers)
