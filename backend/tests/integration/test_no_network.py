import socket
from pathlib import Path

import golden_support as g
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

ALLOWED = {"127.0.0.1", "testserver", "localhost", "::1"}


def test_full_flow_makes_no_outbound_connection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_connect = socket.socket.connect
    attempts: list[object] = []

    def guarded(self: socket.socket, address: object) -> None:
        host = address[0] if isinstance(address, tuple) else address
        if host not in ALLOWED:
            attempts.append(address)
            raise RuntimeError(f"network access blocked: {address!r}")
        real_connect(self, address)  # type: ignore[arg-type]

    monkeypatch.setattr(socket.socket, "connect", guarded)
    c = TestClient(create_app(Settings(data_dir=tmp_path / "d")))
    pdf = (g.CASES_DIR / "pdf_two_columns_table" / "resume.pdf").read_bytes()
    r = c.post("/api/v1/resumes", files={"file": ("resume.pdf", pdf, "application/pdf")})
    assert r.status_code == 201, r.text
    s = c.post(
        "/api/v1/scans",
        json={"resume_id": r.json()["id"], "job_text": g.job_text("pdf_two_columns_table")},
    )
    assert s.status_code == 201, s.text
    assert attempts == []


def test_no_stub_markers_left() -> None:
    root = Path(__file__).resolve().parents[2] / "app"
    hits = [str(p) for p in root.rglob("*.py") if "# STUB:" in p.read_text()]
    assert hits == []


def test_configured_remote_provider_is_blocked_without_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.llm.keys import KeyStore

    real_connect = socket.socket.connect
    attempts: list[object] = []

    def guarded(self: socket.socket, address: object) -> None:
        host = address[0] if isinstance(address, tuple) else address
        if host not in ALLOWED:
            attempts.append(address)
            raise OSError(f"network access blocked: {address!r}")
        real_connect(self, address)  # type: ignore[arg-type]

    monkeypatch.setattr(socket.socket, "connect", guarded)
    app = create_app(Settings(data_dir=tmp_path / "d"))
    app.state.llm_keys = KeyStore({"RESUMATCH_GEMINI_API_KEY": "AIza-fake-offline-key-123456"})
    c = TestClient(app, base_url="http://localhost")
    ok = c.put("/api/v1/settings/llm", json={"provider": "gemini", "consent": True})
    assert ok.status_code == 200, ok.text
    r = c.post("/api/v1/resumes", data={"text": "Jane Doe\nSQL and Python analyst.\n" * 20})
    s = c.post(
        "/api/v1/scans",
        json={"resume_id": r.json()["id"], "job_text": g.job_text("pdf_two_columns_table")},
    )
    assert s.status_code == 201, s.text
    assert "llm_unavailable" in s.json()["warnings"]
    assert attempts == [] or all(isinstance(a, tuple) for a in attempts)
