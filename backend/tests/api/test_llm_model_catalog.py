import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm import http
from app.llm.errors import ProviderError
from app.llm.keys import KeyStore
from app.llm.model_catalog import clear_cache
from app.main import create_app

URL = "/api/v1/settings/llm"
SKILLS = {"skills": [{"name": "dbt", "category": "hard"}]}


def make(tmp_path: Path, env: dict[str, str] | None = None, **kw: Any) -> TestClient:
    app = create_app(Settings(data_dir=tmp_path / "d", **kw))
    app.state.llm_keys = KeyStore(env or {})
    return TestClient(app, base_url="http://localhost")


@pytest.fixture(autouse=True)
def _reset_catalog_cache() -> Any:
    clear_cache()
    yield
    clear_cache()


@pytest.mark.parametrize("provider_id", ["openrouter", "openai", "gemini"])
def test_curated_models_no_outbound_http(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider_id: str
) -> None:
    def fail(*a: Any, **k: Any) -> Any:
        raise AssertionError("http.get_json must not be called for curated fetch")

    monkeypatch.setattr(http, "get_json", fail)
    c = make(tmp_path)
    r = c.get(f"{URL}/providers/{provider_id}/models")
    assert r.status_code == 200
    body = r.json()
    assert body["provider"] == provider_id
    assert body["source"] == "curated"
    assert len(body["models"]) > 0


def test_unknown_provider_models_404(tmp_path: Path) -> None:
    c = make(tmp_path)
    r = c.get(f"{URL}/providers/nope/models")
    assert r.status_code == 404


def test_refresh_openrouter_filters_and_caches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def fake_get(url: str, headers: dict[str, str], timeout_s: float, provider: str = "") -> Any:
        calls.append(url)
        return {
            "data": [
                {
                    "id": "google/gemini-2.5-flash",
                    "name": "Google: Gemini 2.5 Flash",
                    "context_length": 1048576,
                    "architecture": {"output_modalities": ["text"]},
                    "supported_parameters": ["structured_outputs"],
                },
                {
                    "id": "openai/text-embedding-3-small",
                    "name": "Embedding",
                    "architecture": {"output_modalities": ["text"]},
                },
                {
                    "id": "black-forest-labs/flux-image",
                    "name": "Flux Image",
                    "architecture": {"output_modalities": ["image"]},
                },
                {
                    "id": "meta-llama/llama-3.3-70b-instruct",
                    "name": "Llama 3.3",
                    "architecture": {"output_modalities": ["text"]},
                    "supported_parameters": ["temperature"],
                },
            ]
        }

    monkeypatch.setattr(http, "get_json", fake_get)
    c = make(tmp_path, {"RESUMATCH_OPENROUTER_API_KEY": "sk-or-test-1234"})

    r1 = c.get(f"{URL}/providers/openrouter/models?refresh=true")
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["source"] == "live"
    assert len(calls) == 1
    by_id = {m["id"]: m for m in d1["models"]}
    assert "google/gemini-2.5-flash" in by_id
    assert by_id["google/gemini-2.5-flash"]["supports_json_schema"] is True
    assert "meta-llama/llama-3.3-70b-instruct" in by_id
    assert by_id["meta-llama/llama-3.3-70b-instruct"]["supports_json_schema"] is False
    assert "openai/text-embedding-3-small" not in by_id
    assert "black-forest-labs/flux-image" not in by_id

    r2 = c.get(f"{URL}/providers/openrouter/models?refresh=false")
    assert r2.status_code == 200
    assert r2.json()["source"] == "live"
    assert len(calls) == 1


def test_refresh_openai_filters_and_key_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*a: Any, **k: Any) -> Any:
        raise AssertionError("http.get_json must not be called without API key")

    monkeypatch.setattr(http, "get_json", fail)
    c_no_key = make(tmp_path)
    r_missing = c_no_key.get(f"{URL}/providers/openai/models?refresh=true")
    assert r_missing.status_code == 200
    assert r_missing.json()["warning"] == "key_missing"
    assert r_missing.json()["source"] == "curated"

    def fake_get(url: str, headers: dict[str, str], timeout_s: float, provider: str = "") -> Any:
        assert url.endswith("/models")
        return {
            "data": [
                {"id": "gpt-4.1-mini"},
                {"id": "o4-mini"},
                {"id": "text-embedding-3-large"},
                {"id": "whisper-1"},
            ]
        }

    monkeypatch.setattr(http, "get_json", fake_get)
    c = make(tmp_path, {"RESUMATCH_OPENAI_API_KEY": "sk-test-1234"})
    r = c.get(f"{URL}/providers/openai/models?refresh=true")
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "live"
    by_id = {m["id"]: m for m in body["models"]}
    assert "gpt-4.1-mini" in by_id and by_id["gpt-4.1-mini"]["is_reasoning"] is False
    assert "o4-mini" in by_id and by_id["o4-mini"]["is_reasoning"] is True
    assert "text-embedding-3-large" not in by_id
    assert "whisper-1" not in by_id


def test_refresh_gemini_header_and_prefix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, dict[str, str]]] = []

    def fake_get(url: str, headers: dict[str, str], timeout_s: float, provider: str = "") -> Any:
        seen.append((url, dict(headers)))
        return {
            "models": [
                {
                    "name": "models/gemini-2.5-flash",
                    "displayName": "Gemini 2.5 Flash",
                    "supportedGenerationMethods": ["generateContent"],
                    "inputTokenLimit": 1048576,
                },
                {
                    "name": "models/text-embedding-004",
                    "supportedGenerationMethods": ["embedContent"],
                },
            ]
        }

    monkeypatch.setattr(http, "get_json", fake_get)
    c = make(tmp_path, {"RESUMATCH_GEMINI_API_KEY": "AIza-secret-1234"})
    r = c.get(f"{URL}/providers/gemini/models?refresh=true")
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "live"
    assert len(seen) == 1
    url, headers = seen[0]
    assert "/v1beta/models" in url
    assert "?key=" not in url and "key=" not in url
    assert headers.get("x-goog-api-key") == "AIza-secret-1234"
    ids = [m["id"] for m in body["models"]]
    assert ids == ["gemini-2.5-flash"]


def test_refresh_ollama_tags(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_get(url: str, headers: dict[str, str], timeout_s: float, provider: str = "") -> Any:
        assert url.endswith("/api/tags")
        return {"models": [{"name": "llama3.2"}, {"name": "qwen2.5:7b"}]}

    monkeypatch.setattr(http, "get_json", fake_get)
    c = make(tmp_path)
    r = c.get(f"{URL}/providers/ollama/models?refresh=true")
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "live"
    assert [m["id"] for m in body["models"]] == ["llama3.2", "qwen2.5:7b"]


def test_refresh_provider_error_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_get(*a: Any, **k: Any) -> Any:
        raise ProviderError("unreachable")

    monkeypatch.setattr(http, "get_json", fake_get)
    c = make(tmp_path, {"RESUMATCH_OPENROUTER_API_KEY": "sk-or-test-1234"})
    r = c.get(f"{URL}/providers/openrouter/models?refresh=true")
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "curated_fallback"
    assert body["warning"] == "unreachable"
    assert len(body["models"]) > 0


def test_refresh_openai_compatible_ssrf_blocked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail_open(*a: Any, **k: Any) -> Any:
        raise AssertionError("http._open must not be invoked for blocked URL")

    monkeypatch.setattr(http, "_open", fail_open)
    c = make(
        tmp_path,
        {"RESUMATCH_OPENAI_COMPATIBLE_API_KEY": "sk-test"},
        llm_provider="openai_compatible",
        llm_url="http://169.254.169.254/latest/meta-data",
    )
    r = c.get(f"{URL}/providers/openai_compatible/models?refresh=true")
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "curated_fallback"
    assert body["warning"] == "blocked_url"


def test_model_regex_validation_on_put(tmp_path: Path) -> None:
    c = make(tmp_path)
    ok = c.put(URL, json={"target": "openrouter", "model": "custom/my-model:v1.2"})
    assert ok.status_code == 200
    bad = c.put(URL, json={"target": "openrouter", "model": "bad model!"})
    assert bad.status_code == 422


def test_settings_test_uses_256_max_tokens(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payloads: list[dict[str, Any]] = []

    def ok_gemini(
        url: str, headers: dict[str, Any], body: dict[str, Any], *a: Any, **k: Any
    ) -> dict[str, Any]:
        payloads.append(body)
        return {"candidates": [{"content": {"parts": [{"text": json.dumps(SKILLS)}]}}]}

    monkeypatch.setattr(http, "post_json", ok_gemini)
    c = make(tmp_path, {"RESUMATCH_GEMINI_API_KEY": "AIza-secret-1234"})
    c.put(URL, json={"target": "gemini", "consent": True})
    r = c.post(URL + "/test", json={"provider": "gemini"})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert len(payloads) == 1
    assert payloads[0]["generationConfig"]["maxOutputTokens"] == 256

    payloads.clear()

    def ok_openai(
        url: str, headers: dict[str, Any], body: dict[str, Any], *a: Any, **k: Any
    ) -> dict[str, Any]:
        payloads.append(body)
        return {"choices": [{"message": {"content": json.dumps(SKILLS)}}]}

    monkeypatch.setattr(http, "post_json", ok_openai)
    c2 = make(tmp_path, {"RESUMATCH_OPENAI_API_KEY": "sk-test-1234"})
    c2.put(URL, json={"target": "openai", "consent": True})
    r2 = c2.post(URL + "/test", json={"provider": "openai"})
    assert r2.status_code == 200 and r2.json()["ok"] is True
    assert len(payloads) == 1
    assert payloads[0]["max_completion_tokens"] == 256
