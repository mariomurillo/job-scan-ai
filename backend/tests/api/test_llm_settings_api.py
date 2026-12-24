from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm import http
from app.llm.errors import ProviderError
from app.llm.keys import KeyStore
from app.main import create_app

KEY = "AIzaSECRETSECRETSECRET123456"
URL = "/api/v1/settings/llm"
SKILLS = {"skills": [{"name": "dbt", "category": "hard"}]}


def make(tmp_path: Path, env: dict[str, str] | None = None, **kw: Any) -> TestClient:
    app = create_app(Settings(data_dir=tmp_path / "d", **kw))
    app.state.llm_keys = KeyStore(env or {})
    return TestClient(app, base_url="http://localhost")


@pytest.fixture
def c(tmp_path: Path) -> TestClient:
    return make(tmp_path, {"RESUMATCH_GEMINI_API_KEY": KEY})


def prov(data: dict[str, Any], pid: str) -> dict[str, Any]:
    return next(p for p in data["providers"] if p["id"] == pid)


def test_get_defaults(c: TestClient) -> None:
    d = c.get(URL).json()
    assert d["provider"] == "none" and d["bound_local"] is True
    g = prov(d, "gemini")
    assert g["key_configured"] and g["key_hint"] == "\u20266456".replace("6456", KEY[-4:])
    assert g["key_env"] == "RESUMATCH_GEMINI_API_KEY" and g["is_remote"]
    assert not prov(d, "openai")["key_configured"]
    assert len(c.get(URL + "/providers").json()["items"]) == 12


def test_activate_needs_consent_then_ok(c: TestClient) -> None:
    r = c.put(URL, json={"provider": "gemini"})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "consent_required")
    assert c.get(URL).json()["provider"] == "none"
    r = c.put(URL, json={"provider": "gemini", "consent": True})
    assert r.status_code == 200 and r.json()["provider"] == "gemini"
    r = c.put(URL, json={"target": "gemini", "consent": False})
    assert r.json()["provider"] == "none"


def test_key_missing_and_no_change(c: TestClient) -> None:
    r = c.put(URL, json={"provider": "openai", "consent": True, "model": "gpt-x"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "key_missing"
    assert "RESUMATCH_OPENAI_API_KEY" in r.json()["error"]["message"]
    o = prov(c.get(URL).json(), "openai")
    assert not o["consent"] and o["model"] != "gpt-x"


def test_save_without_activating_and_unknown(c: TestClient) -> None:
    r = c.put(URL, json={"target": "openai", "model": "gpt-x"})
    assert r.status_code == 200 and prov(r.json(), "openai")["model"] == "gpt-x"
    assert c.put(URL, json={"provider": "nope"}).status_code == 404


def test_api_key_rejected_without_echo(c: TestClient) -> None:
    r = c.put(URL, json={"provider": "gemini", "api_key": "sk-ECHOMEECHOMEECHOME12"})
    assert r.status_code == 422 and "ECHOME" not in r.text


def test_blocked_url(c: TestClient) -> None:
    r = c.put(URL, json={"target": "ollama", "base_url": "http://169.254.169.254/"})
    assert r.status_code == 422 and r.json()["error"]["field"] == "base_url"
    r = c.put(URL, json={"target": "openai", "base_url": "https://x.example"})
    assert r.status_code == 422


def test_local_ollama_no_consent(c: TestClient) -> None:
    r = c.put(URL, json={"provider": "ollama", "base_url": "http://host.docker.internal:11434"})
    assert r.status_code == 200 and prov(r.json(), "ollama")["is_remote"] is False
    r = c.put(URL, json={"target": "ollama", "base_url": "http://192.168.1.10:11434"})
    assert prov(r.json(), "ollama")["is_remote"] is True
    assert r.json()["provider"] == "ollama"  # still active, now remote without consent


def test_env_locks(tmp_path: Path) -> None:
    c = make(tmp_path, llm_provider="ollama", llm_model="m1")
    d = c.get(URL).json()
    assert d["provider"] == "ollama" and "model" in prov(d, "ollama")["locked_fields"]
    r = c.put(URL, json={"target": "ollama", "model": "x"})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "locked_by_env")
    assert c.put(URL, json={"provider": "none"}).status_code == 409


def test_test_endpoint(c: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def ok(url: str, *a: Any, **k: Any) -> dict[str, Any]:
        calls.append(url)
        return {
            "candidates": [{"content": {"parts": [{"text": __import__("json").dumps(SKILLS)}]}}]
        }

    monkeypatch.setattr(http, "post_json", ok)
    c.put(URL, json={"target": "gemini", "consent": True})
    r = c.post(URL + "/test", json={"provider": "gemini"})
    assert r.json()["ok"] is True and calls

    def bad(*a: Any, **k: Any) -> dict[str, Any]:
        raise ProviderError("auth_failed")

    monkeypatch.setattr(http, "post_json", bad)
    r = c.post(URL + "/test", json={"provider": "gemini"}).json()
    assert r["ok"] is False and r["code"] == "auth_failed"
    assert c.post(URL + "/test", json={"provider": "openai"}).json()["ok"] is False


def test_rate_limit(c: TestClient) -> None:
    codes = [c.post(URL + "/test", json={"provider": "none"}).status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]


def test_meta_llm(c: TestClient) -> None:
    llm = c.get("/api/v1/meta").json()["llm"]
    assert llm == {"provider": "none", "label": "Disabled", "is_remote": False, "usable": False}


def test_no_endpoint_leaks_key(c: TestClient) -> None:
    c.put(URL, json={"provider": "gemini", "consent": True})
    texts = [
        c.get(URL).text,
        c.get(URL + "/providers").text,
        c.get("/api/v1/meta").text,
        c.post(URL + "/test", json={"provider": "gemini"}).text,
        c.put(URL, json={"provider": "gemini", "api_key": KEY}).text,
    ]
    assert all(KEY not in t for t in texts)
