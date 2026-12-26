from typing import Any

import pytest
from adapter_support import SECRET, SKILLS_JSON, assert_error_codes, install

from app.llm.base import ExtractedSkill
from app.llm.errors import ProviderError
from app.llm.openai_compat import OpenAICompatExtractor
from app.llm.registry import PROVIDERS

PRESETS = [p for p in PROVIDERS.values() if p.adapter == "openai_compat"]
PRESET_IDS = [p.id for p in PRESETS]
FREE_FORM = {"openrouter", "openai_compatible"}  # no default model and/or URL


def _make(pid: str, key: str | None = SECRET) -> OpenAICompatExtractor:
    info = PROVIDERS[pid]
    model = info.default_model or "vendor/some-model"
    url = info.default_base_url or "http://localhost:1234/v1"
    return OpenAICompatExtractor(info, model, url, key)


def _resp(content: Any) -> dict[str, Any]:
    return {"choices": [{"message": {"content": content}}]}


def test_registry_has_all_presets() -> None:
    assert set(PRESET_IDS) == {
        "openrouter",
        "mistral",
        "groq",
        "deepseek",
        "xai",
        "openai_compatible",
    }


@pytest.mark.parametrize("pid", PRESET_IDS)
def test_preset_url_header_and_body(monkeypatch: pytest.MonkeyPatch, pid: str) -> None:
    info = PROVIDERS[pid]
    rec = install(monkeypatch, _resp(SKILLS_JSON))
    assert _make(pid).extract("job") == [ExtractedSkill(name="dbt", category="hard")]
    call = rec.last
    base = (info.default_base_url or "http://localhost:1234/v1").rstrip("/")
    assert call["url"] == f"{base}/chat/completions"
    assert call["headers"] == {"Authorization": f"Bearer {SECRET}"}
    assert SECRET not in call["url"]
    assert call["provider"] == pid
    fmt = call["payload"]["response_format"]
    if info.json_mode == "schema":
        assert fmt["type"] == "json_schema" and fmt["json_schema"]["strict"] is True
    else:
        assert fmt == {"type": "json_object"}
    tokens = "max_completion_tokens" if pid in ("groq", "openrouter") else "max_tokens"
    assert tokens in call["payload"]
    assert ("provider" in call["payload"]) == (pid == "openrouter")


def test_openrouter_requires_parameters(monkeypatch: pytest.MonkeyPatch) -> None:
    rec = install(monkeypatch, _resp(SKILLS_JSON))
    _make("openrouter").extract("job")
    assert rec.last["payload"]["provider"] == {"require_parameters": True}


def test_deepseek_json_mode_and_blank_content(monkeypatch: pytest.MonkeyPatch) -> None:
    rec = install(monkeypatch, _resp(""))
    with pytest.raises(ProviderError) as exc:
        _make("deepseek").extract("job")
    assert exc.value.code == "invalid_response"
    body = rec.last["payload"]
    assert body["response_format"] == {"type": "json_object"}
    assert "json" in body["messages"][0]["content"].lower()


def test_openai_compatible_without_key_has_no_authorization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rec = install(monkeypatch, _resp(SKILLS_JSON))
    _make("openai_compatible", key=None).extract("job")
    assert rec.last["headers"] == {}


@pytest.mark.parametrize("pid", PRESET_IDS)
def test_preset_errors_without_key_leak(monkeypatch: pytest.MonkeyPatch, pid: str) -> None:
    assert_error_codes(monkeypatch, lambda: _make(pid))


def test_refusal_is_invalid(monkeypatch: pytest.MonkeyPatch) -> None:
    install(monkeypatch, {"choices": [{"message": {"content": None, "refusal": "no"}}]})
    with pytest.raises(ProviderError):
        _make("mistral").extract("job")
