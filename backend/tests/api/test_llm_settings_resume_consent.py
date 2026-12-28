from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.config import Settings
from app.llm.keys import KeyStore
from app.llm.settings_store import resolve
from app.main import create_app

URL = "/api/v1/settings/llm"
OPENROUTER_KEY = "sk-or-v1-SECRETSECRET123456"
OPENAI_COMPAT_KEY = "sk-compat-SECRETSECRET123456"


def make(tmp_path: Path, env: dict[str, str] | None = None, **kw: Any) -> TestClient:
    app = create_app(Settings(data_dir=tmp_path / "d", **kw))
    app.state.llm_keys = KeyStore(env or {})
    return TestClient(app, base_url="http://localhost")


def prov(data: dict[str, Any], pid: str) -> dict[str, Any]:
    return next(p for p in data["providers"] if p["id"] == pid)


def test_env_provider_allows_db_consents(tmp_path: Path) -> None:
    c = make(
        tmp_path,
        {"RESUMATCH_OPENROUTER_API_KEY": OPENROUTER_KEY},
        llm_provider="openrouter",
        llm_model="google/gemini-2.5-flash",
        llm_resume_consent=False,
    )
    d = c.get(URL).json()
    p = prov(d, "openrouter")
    assert "provider" in p["locked_fields"]
    assert "consent" not in p["locked_fields"]
    assert "resume_consent" not in p["locked_fields"]

    r = c.put(URL, json={"target": "openrouter", "consent": True, "resume_consent": True})
    assert r.status_code == 200
    p = prov(r.json(), "openrouter")
    assert p["consent"] is True
    assert p["resume_consent"] is True
    assert p["usable"] is True

    with c.app.state.session_factory() as db:
        resolved = resolve(db, c.app.state.settings, c.app.state.llm_keys, "openrouter")
        assert resolved.usable is True
        assert resolved.consent is True
        assert resolved.resume_consent is True


def test_resume_consent_requires_remote_consent(tmp_path: Path) -> None:
    c = make(
        tmp_path,
        {"RESUMATCH_OPENROUTER_API_KEY": OPENROUTER_KEY},
        llm_provider="openrouter",
        llm_model="google/gemini-2.5-flash",
    )
    r = c.put(URL, json={"target": "openrouter", "resume_consent": True})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "consent_required"
    p = prov(c.get(URL).json(), "openrouter")
    assert p["consent"] is False
    assert p["resume_consent"] is False


def test_revoking_consent_revokes_resume_consent(tmp_path: Path) -> None:
    c = make(tmp_path, {"RESUMATCH_OPENROUTER_API_KEY": OPENROUTER_KEY})
    r = c.put(URL, json={"target": "openrouter", "consent": True, "resume_consent": True})
    assert r.status_code == 200
    p = prov(r.json(), "openrouter")
    assert p["consent"] is True
    assert p["resume_consent"] is True

    r = c.put(URL, json={"target": "openrouter", "consent": False})
    assert r.status_code == 200
    p = prov(r.json(), "openrouter")
    assert p["consent"] is False
    assert p["resume_consent"] is False


def test_changing_base_url_host_revokes_both_consents(tmp_path: Path) -> None:
    c = make(tmp_path, {"RESUMATCH_OPENAI_COMPATIBLE_API_KEY": OPENAI_COMPAT_KEY})
    r = c.put(
        URL,
        json={
            "target": "openai_compatible",
            "model": "m1",
            "base_url": "https://api-one.example.com/v1",
            "consent": True,
            "resume_consent": True,
        },
    )
    assert r.status_code == 200
    p = prov(r.json(), "openai_compatible")
    assert p["consent"] is True
    assert p["resume_consent"] is True

    r = c.put(
        URL,
        json={
            "target": "openai_compatible",
            "base_url": "https://api-two.example.com/v1",
        },
    )
    assert r.status_code == 200
    p = prov(r.json(), "openai_compatible")
    assert p["consent"] is False
    assert p["resume_consent"] is False
