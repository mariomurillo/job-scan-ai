"""Tests for dynamic json_schema naming, markdown JSON fence stripping, and OpenRouter fallback."""

import json
from typing import Any

import pytest
from adapter_support import SECRET, SKILLS_JSON

from app.llm import http
from app.llm._common import chat_body, strip_json_fence
from app.llm.base import ExtractedSkill
from app.llm.errors import ProviderError
from app.llm.openai import OpenAIExtractor
from app.llm.openai_compat import OpenAICompatExtractor
from app.llm.registry import PROVIDERS

EDITS_SCHEMA: dict[str, Any] = {
    "title": "rewrite_edits",
    "type": "object",
    "properties": {"edits": {"type": "array", "items": {"type": "string"}}},
    "required": ["edits"],
    "additionalProperties": False,
}


def _make_compat(pid: str) -> OpenAICompatExtractor:
    info = PROVIDERS[pid]
    model = info.default_model or "vendor/some-model"
    url = info.default_base_url or "http://localhost:1234/v1"
    return OpenAICompatExtractor(info, model, url, SECRET)


def _chat_resp(content: str) -> dict[str, Any]:
    return {"choices": [{"message": {"content": content}}]}


def _install_sequence(monkeypatch: pytest.MonkeyPatch, outcomes: list[Any]) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    remaining = list(outcomes)

    def fake(
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
        timeout_s: float,
        provider: str = "",
    ) -> dict[str, Any]:
        calls.append(
            {
                "url": url,
                "headers": headers,
                "payload": payload,
                "timeout": timeout_s,
                "provider": provider,
            }
        )
        outcome = remaining.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome  # type: ignore[no-any-return]

    monkeypatch.setattr(http, "post_json", fake)
    return calls


# --- Dynamic json_schema.name ---


def test_chat_body_default_schema_name_is_skills() -> None:
    body_none = chat_body("gpt-6-luna", "prompt", "schema", "max_completion_tokens")
    assert body_none["response_format"]["json_schema"]["name"] == "skills"

    body_no_title = chat_body(
        "gpt-6-luna", "prompt", "schema", "max_completion_tokens", schema={"type": "object"}
    )
    assert body_no_title["response_format"]["json_schema"]["name"] == "skills"

    body_blank = chat_body(
        "gpt-6-luna",
        "prompt",
        "schema",
        "max_completion_tokens",
        schema={"title": "   ", "type": "object"},
    )
    assert body_blank["response_format"]["json_schema"]["name"] == "skills"


@pytest.mark.parametrize("title", ["rewrite_edits", "summary_synthesis", "skill_categorization"])
def test_chat_body_uses_schema_title_for_json_schema_name(title: str) -> None:
    schema = {"title": title, "type": "object", "properties": {}, "additionalProperties": False}
    body = chat_body("gpt-6-luna", "prompt", "schema", "max_completion_tokens", schema=schema)
    js = body["response_format"]["json_schema"]
    assert js["name"] == title
    assert js["strict"] is True
    assert js["schema"] == schema

    openai_req = OpenAIExtractor(PROVIDERS["openai"], None, None, SECRET)._request("p", schema)
    assert openai_req[2]["response_format"]["json_schema"]["name"] == title

    compat_req = _make_compat("openrouter")._request("p", schema)
    assert compat_req[2]["response_format"]["json_schema"]["name"] == title


def test_chat_body_object_mode_ignores_schema_title() -> None:
    body = chat_body("m", "p", "object", "max_tokens", schema=EDITS_SCHEMA)
    assert body["response_format"] == {"type": "json_object"}


def test_openai_gpt6_luna_omits_temperature_and_sets_reasoning_effort() -> None:
    body = OpenAIExtractor(PROVIDERS["openai"], "gpt-6-luna", None, SECRET)._request("p")[2]
    assert "temperature" not in body
    assert body["reasoning_effort"] == "low"


# --- Markdown JSON fence stripping ---


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, None),
        ('{"edits": []}', '{"edits": []}'),
        ("", ""),
        ("   ", "   "),
        ('```json\n{"edits": []}\n```', '{"edits": []}'),
        ('  ```JSON\r\n{\n  "summary": "ok"\n}\r\n```  ', '{\n  "summary": "ok"\n}'),
        ('```\n{"groups": []}\n```', '{"groups": []}'),
        ('```json {"a": 1} ```', '{"a": 1}'),
        ('```{"a": 1}```', '{"a": 1}'),
        ("```python\nprint(1)\n```", "```python\nprint(1)\n```"),
    ],
)
def test_strip_json_fence(raw: str | None, expected: str | None) -> None:
    assert strip_json_fence(raw) == expected


def test_complete_and_extract_strip_markdown_fences(monkeypatch: pytest.MonkeyPatch) -> None:
    fenced_edits = '```json\n{"edits": ["ok"]}\n```'
    fenced_skills = f"```json\n{SKILLS_JSON}\n```"
    _install_sequence(monkeypatch, [_chat_resp(fenced_edits), _chat_resp(fenced_skills)])

    adapter = _make_compat("deepseek")
    assert adapter.complete("polish", schema=EDITS_SCHEMA) == '{"edits": ["ok"]}'
    assert adapter.extract("job") == [ExtractedSkill(name="dbt", category="hard")]


# --- OpenRouter json_schema -> json_object fallback ---


@pytest.mark.parametrize("code", ["model_not_found", "bad_request"])
def test_openrouter_complete_falls_back_to_json_object(
    monkeypatch: pytest.MonkeyPatch, code: str
) -> None:
    fenced = '```json\n{"edits": ["polished"]}\n```'
    calls = _install_sequence(monkeypatch, [ProviderError(code), _chat_resp(fenced)])

    out = _make_compat("openrouter").complete("polish prompt", timeout_s=10.0, schema=EDITS_SCHEMA)
    assert out == '{"edits": ["polished"]}'
    assert len(calls) == 2

    first, second = calls
    assert first["payload"]["response_format"]["type"] == "json_schema"
    assert first["payload"]["response_format"]["json_schema"]["name"] == "rewrite_edits"
    assert first["payload"]["provider"] == {"require_parameters": True}
    assert "max_completion_tokens" in first["payload"]

    assert second["payload"]["response_format"] == {"type": "json_object"}
    assert "provider" not in second["payload"]
    assert "max_completion_tokens" in second["payload"]
    assert second["url"] == first["url"]
    assert second["headers"] == first["headers"]
    assert second["timeout"] >= 1.0


@pytest.mark.parametrize("code", ["model_not_found", "bad_request"])
def test_openrouter_extract_falls_back_to_json_object(
    monkeypatch: pytest.MonkeyPatch, code: str
) -> None:
    fenced_skills = f"```json\n{SKILLS_JSON}\n```"
    calls = _install_sequence(monkeypatch, [ProviderError(code), _chat_resp(fenced_skills)])

    skills = _make_compat("openrouter").extract("Need dbt experience", timeout_s=10.0)
    assert skills == [ExtractedSkill(name="dbt", category="hard")]
    assert len(calls) == 2
    assert calls[0]["payload"]["response_format"]["type"] == "json_schema"
    assert calls[0]["payload"]["provider"] == {"require_parameters": True}
    assert calls[1]["payload"]["response_format"] == {"type": "json_object"}
    assert "provider" not in calls[1]["payload"]


def test_openrouter_fallback_retries_only_once(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _install_sequence(
        monkeypatch, [ProviderError("model_not_found"), ProviderError("bad_request")]
    )
    with pytest.raises(ProviderError) as exc:
        _make_compat("openrouter").complete("prompt", timeout_s=10.0, schema=EDITS_SCHEMA)
    assert exc.value.code == "bad_request"
    assert len(calls) == 2


def test_openrouter_skips_fallback_when_budget_exhausted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _install_sequence(monkeypatch, [ProviderError("model_not_found")])
    with pytest.raises(ProviderError) as exc:
        _make_compat("openrouter").complete("prompt", timeout_s=0.4, schema=EDITS_SCHEMA)
    assert exc.value.code == "model_not_found"
    assert len(calls) == 1


@pytest.mark.parametrize(
    "code",
    [
        "auth_failed",
        "rate_limited",
        "timeout",
        "provider_unavailable",
        "unreachable",
        "blocked_url",
        "invalid_response",
    ],
)
def test_openrouter_never_retries_non_schema_errors(
    monkeypatch: pytest.MonkeyPatch, code: str
) -> None:
    calls = _install_sequence(monkeypatch, [ProviderError(code)])
    with pytest.raises(ProviderError) as exc:
        _make_compat("openrouter").complete("prompt", timeout_s=10.0, schema=EDITS_SCHEMA)
    assert exc.value.code == code
    assert len(calls) == 1

    calls_extract = _install_sequence(monkeypatch, [ProviderError(code)])
    with pytest.raises(ProviderError) as exc2:
        _make_compat("openrouter").extract("job", timeout_s=10.0)
    assert exc2.value.code == code
    assert len(calls_extract) == 1


@pytest.mark.parametrize("pid", ["groq", "mistral", "deepseek", "xai", "openai_compatible"])
@pytest.mark.parametrize("code", ["model_not_found", "bad_request"])
def test_non_openrouter_compat_providers_never_retry_fallback(
    monkeypatch: pytest.MonkeyPatch, pid: str, code: str
) -> None:
    calls = _install_sequence(monkeypatch, [ProviderError(code)])
    with pytest.raises(ProviderError) as exc:
        _make_compat(pid).complete("prompt", timeout_s=10.0, schema=EDITS_SCHEMA)
    assert exc.value.code == code
    assert len(calls) == 1
    assert json.dumps(calls[0]["payload"])  # sanity: valid JSON payload
