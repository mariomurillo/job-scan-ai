"""Apply with the REAL DOCX exporter registered at startup (plan 16e2)."""

import pytest
from fastapi.testclient import TestClient
from rewrite_api_helpers import P, make_rewrite, make_scan

from app.config import Settings
from app.main import create_app
from app.services.rewrite_export_port import set_docx_exporter


@pytest.fixture
def real(tmp_path):  # type: ignore[no-untyped-def]
    set_docx_exporter(None)
    c = TestClient(create_app(Settings(data_dir=tmp_path / "data")), base_url="http://localhost")
    yield c
    c.app.state.engine.dispose()  # type: ignore[attr-defined]
    set_docx_exporter(None)


def test_apply_creates_tailored_resume_and_child_scan(real: TestClient) -> None:
    resume_id, sid = make_scan(real)
    rid = make_rewrite(real, sid)["id"]
    real.patch(f"{P}/rewrites/{rid}", json={"accept_all": True})
    r = real.post(f"{P}/rewrites/{rid}/apply", json={})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["resume_id"] != resume_id
    child = real.get(f"{P}/scans/{body['scan_id']}").json()
    assert child["parent_scan_id"] == sid
    lin = real.get(f"{P}/scans/{body['scan_id']}/lineage").json()["items"]
    assert len(lin) == 2
    again = real.post(f"{P}/rewrites/{rid}/apply", json={})
    assert again.json()["scan_id"] == body["scan_id"]


def test_real_exporter_registered_by_create_app(real: TestClient) -> None:
    from app.rewrite.export.docx import DocxResumeExporter
    from app.services.rewrite_export_port import get_docx_exporter

    assert isinstance(get_docx_exporter(), DocxResumeExporter)
