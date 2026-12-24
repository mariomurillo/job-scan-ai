import pytest
from api_data import JOB_TEXT
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db.models import Scan
from app.schemas import CheckResult
from app.services import scan_service


def test_scan_service_is_transactional(
    client: TestClient, resume_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(resume: object, job: object) -> list[CheckResult]:
        raise RuntimeError("boom")

    monkeypatch.setattr(scan_service, "run_checks", boom)
    with client.app.state.session_factory() as db:  # type: ignore[attr-defined]
        with pytest.raises(RuntimeError):
            scan_service.create_scan(
                db,
                resume_id=resume_id,
                job_text=JOB_TEXT,
                job_title=None,
                company=None,
                parent_scan_id=None,
            )
        assert db.scalar(select(func.count()).select_from(Scan)) == 0
