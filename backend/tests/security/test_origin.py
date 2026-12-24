from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

URL = "/api/v1/settings/llm"


def client(tmp_path: Path, base: str = "http://localhost", peer: str | None = None) -> TestClient:
    kw = {"client": (peer, 1234)} if peer else {}
    return TestClient(create_app(Settings(data_dir=tmp_path)), base_url=base, **kw)


def test_evil_origin(tmp_path: Path) -> None:
    r = client(tmp_path).put(URL, json={}, headers={"Origin": "https://evil.example"})
    assert (r.status_code, r.json()["error"]["code"]) == (403, "forbidden_origin")


def test_cross_site_fetch_metadata(tmp_path: Path) -> None:
    r = client(tmp_path).put(URL, json={}, headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403


def test_allowed_origin(tmp_path: Path) -> None:
    r = client(tmp_path).put(URL, json={}, headers={"Origin": "http://localhost:5173"})
    assert r.status_code == 200


def test_evil_host(tmp_path: Path) -> None:
    r = client(tmp_path, "http://evil.example").get(URL)
    assert (r.status_code, r.json()["error"]["code"]) == (403, "forbidden_host")


def test_allowed_hosts_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RESUMATCH_ALLOWED_HOSTS", "my.box")
    assert client(tmp_path, "http://my.box:8000").get(URL).status_code == 200


def test_non_local_client(tmp_path: Path) -> None:
    c = client(tmp_path, peer="203.0.113.9")
    assert c.get(URL).json()["bound_local"] is False
    r = c.put(URL, json={})
    assert (r.status_code, r.json()["error"]["code"]) == (403, "non_local_client")
    assert c.post(URL + "/test", json={"provider": "none"}).status_code == 403


def test_content_type_required(tmp_path: Path) -> None:
    r = client(tmp_path).put(URL, content="{}", headers={"Content-Type": "text/plain"})
    assert r.status_code == 415
