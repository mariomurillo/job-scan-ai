"""Cross-cutting check: an API key set in the environment never leaves the process."""

import json
import logging
import os
import shutil
import subprocess
import tarfile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm import http
from app.llm.keys import KeyStore
from app.llm.settings_store import ResolvedLlm
from app.main import create_app

MARKER = "sk-ZZKEYMARKERZZ0123456789"
CV_MARKER = "ZZUNIQUEMARKERZZ"
CV_EMAIL = "marker.person@example.com"
URL = "/api/v1/settings/llm"
RESUME = f"Jane Doe\n{CV_EMAIL}\n{CV_MARKER}\nSUMMARY\nData analyst with SQL and Python. " * 10
JOB = "Senior Data Analyst. We need SQL, Python and dbt for modelling. " * 6
REPO = Path(__file__).resolve().parents[3]


class Fake:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def __call__(
        self,
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
        timeout_s: float,
        provider: str = "",
    ) -> dict[str, Any]:
        self.calls.append({"url": url, "headers": headers, "payload": payload})
        content = json.dumps({"skills": [{"name": "dbt", "category": "hard"}]})
        return {"choices": [{"message": {"content": content}}]}


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> Fake:
    f = Fake()
    monkeypatch.setattr(http, "post_json", f)
    return f


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def client(data_dir: Path) -> TestClient:
    app = create_app(Settings(data_dir=data_dir))
    app.state.llm_keys = KeyStore({"RESUMATCH_OPENAI_API_KEY": MARKER})
    return TestClient(app, base_url="http://localhost")


def _headers_text(r: Any) -> str:
    return "\n".join(f"{k}: {v}" for k, v in r.headers.items())


def _flow(client: TestClient, bodies: list[str]) -> str:
    """Run the whole LLM flow; collect every response body and header. Returns the scan id."""

    def keep(r: Any) -> Any:
        bodies.append(r.text + _headers_text(r))
        return r

    keep(client.get(URL + "/providers"))
    keep(client.get(URL))
    r = keep(client.put(URL, json={"provider": "openai", "consent": True}))
    assert r.status_code == 200, r.text
    r = keep(client.post(URL + "/test", json={"provider": "openai"}))
    assert r.json()["ok"] is True, r.text
    r = keep(client.post("/api/v1/resumes", data={"text": RESUME}))
    assert r.status_code == 201, r.text
    r = keep(client.post("/api/v1/scans", json={"resume_id": r.json()["id"], "job_text": JOB}))
    assert r.status_code == 201, r.text
    sid = str(r.json()["id"])
    assert "llm:openai" in r.json()["warnings"]
    r = keep(client.patch(f"/api/v1/scans/{sid}", json={"excluded_skills": ["dbt"]}))
    assert r.status_code == 200, r.text
    keep(client.get(f"/api/v1/scans/{sid}"))
    keep(client.get("/api/v1/scans"))
    keep(client.get("/api/v1/meta"))
    keep(client.get("/api/v1/health"))
    return sid


def test_marker_absent_everywhere(
    client: TestClient,
    fake: Fake,
    data_dir: Path,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    caplog.set_level(logging.DEBUG)
    bodies: list[str] = []
    _flow(client, bodies)

    # 1. response bodies and headers
    assert all(MARKER not in b for b in bodies)
    # 2. captured logs
    assert MARKER not in caplog.text
    assert all(MARKER not in r.getMessage() for r in caplog.records)
    # 3. database rows
    with client.app.state.session_factory() as db:  # type: ignore[attr-defined]
        rows = db.connection().exec_driver_sql("SELECT report_json, llm_json FROM scans").all()
    assert rows and all(MARKER not in (c or "") for row in rows for c in row)
    # 4. raw bytes of db, -wal and -shm
    files = list(data_dir.glob("jobscan.db*"))
    assert files
    assert all(MARKER.encode() not in f.read_bytes() for f in files)
    # 5. reprs
    resolved = ResolvedLlm(
        provider="openai",
        model="m",
        base_url="https://x.example",
        extra={},
        api_key=client.app.state.llm_keys.get("openai"),  # type: ignore[attr-defined]
        is_remote=True,
        consent=True,
        source={},
        usable=True,
        reason=None,
    )
    for obj in (resolved, client.app.state.settings, client.app.state.llm_keys):  # type: ignore[attr-defined]
        assert MARKER not in repr(obj) and MARKER not in str(obj)

    # 6. backup tarball made by scripts/backup.sh over the test data directory
    root = tmp_path / "proj"
    (root / "scripts").mkdir(parents=True)
    shutil.copy(REPO / "scripts" / "backup.sh", root / "scripts" / "backup.sh")
    shutil.copytree(data_dir, root / "data")
    proc = subprocess.run(
        ["bash", str(root / "scripts" / "backup.sh")],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        # Port 1 is never a live backend: keeps the test independent of any dev server.
        env={**os.environ, "BACKEND_PORT": "1"},
    )
    assert proc.returncode == 0, proc.stderr
    tars = list((root / "backups").glob("*.tar.gz"))
    assert len(tars) == 1
    with tarfile.open(tars[0]) as tar:
        members = [m for m in tar.getmembers() if m.isfile()]
        assert members
        for m in members:
            f = tar.extractfile(m)
            assert f is not None and MARKER.encode() not in f.read()


def test_key_goes_in_header_only_and_cv_not_sent(client: TestClient, fake: Fake) -> None:
    _flow(client, [])
    assert fake.calls
    for call in fake.calls:
        assert call["headers"]["Authorization"] == f"Bearer {MARKER}"
        assert MARKER not in call["url"]
        body = json.dumps(call["payload"])
        assert MARKER not in body
        assert CV_MARKER not in body and CV_EMAIL not in body and "Jane Doe" not in body


def test_provider_error_body_with_key_is_not_surfaced(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A 401 whose body echoes the key must not reach the error text, logs or responses."""
    caplog.set_level(logging.DEBUG)

    def echo_401(req: Any, timeout_s: float) -> tuple[int, bytes]:
        return 401, f'{{"error": "bad key {MARKER}"}}'.encode()

    monkeypatch.setattr(http, "_open", echo_401)
    assert client.put(URL, json={"provider": "openai", "consent": True}).status_code == 200
    r = client.post(URL + "/test", json={"provider": "openai"})
    assert r.json()["ok"] is False and r.json()["code"] == "auth_failed"
    resume = client.post("/api/v1/resumes", data={"text": RESUME}).json()["id"]
    s = client.post("/api/v1/scans", json={"resume_id": resume, "job_text": JOB})
    assert s.status_code == 201 and "llm_unavailable" in s.json()["warnings"]
    texts = [r.text, _headers_text(r), s.text, caplog.text]
    with pytest.raises(Exception) as exc:  # noqa: B017, PT011
        http.post_json("https://api.openai.com/v1/chat/completions", {}, {}, 5.0, "openai")
    texts.append(str(exc.value) + repr(exc.value))
    assert all(MARKER not in t for t in texts)


def test_api_key_field_rejected_without_echo(client: TestClient) -> None:
    r = client.put(URL, json={"provider": "openai", "api_key": MARKER})
    assert r.status_code == 422
    assert MARKER not in r.text and MARKER not in _headers_text(r)
    assert client.get(URL).json()["provider"] == "none"
