from pathlib import Path

import pytest
from api_data import RESUME_TEXT
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data", max_upload_bytes=1000)


@pytest.fixture
def client(settings: Settings):  # type: ignore[no-untyped-def]
    c = TestClient(create_app(settings))
    yield c
    c.app.state.engine.dispose()  # type: ignore[attr-defined]


@pytest.fixture
def resume_id(client: TestClient) -> str:
    r = client.post("/api/v1/resumes", data={"text": RESUME_TEXT})
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


@pytest.fixture
def rw(tmp_path: Path):  # type: ignore[no-untyped-def]
    """Client on a localhost base URL (the Host check rejects `testserver`) + fake exporter."""
    from rewrite_api_helpers import FakeDocx

    from app.services.rewrite_export_port import set_docx_exporter

    set_docx_exporter(FakeDocx())
    app = create_app(Settings(data_dir=tmp_path / "data"))
    yield TestClient(app, base_url="http://localhost")
    app.state.engine.dispose()
    set_docx_exporter(None)
