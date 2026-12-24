import json
from typing import Any

import pytest
from adapter_support import SECRET, SKILLS_JSON, assert_error_codes, install

from app.llm.anthropic import AnthropicExtractor
from app.llm.base import ExtractedSkill
from app.llm.errors import BUDGET_LOCAL_S, BUDGET_REMOTE_S, ProviderError
from app.llm.gemini import GeminiExtractor
from app.llm.ollama import OllamaExtractor
from app.llm.openai import OpenAIExtractor
from app.llm.registry import PROVIDERS

OK = [ExtractedSkill(name="dbt", category="hard")]


def _ollama() -> OllamaExtractor:
    return OllamaExtractor(PROVIDERS["ollama"], None, None, None)


def _gemini() -> GeminiExtractor:
    return GeminiExtractor(PROVIDERS["gemini"], None, None, SECRET)


def _anthropic() -> AnthropicExtractor:
    return AnthropicExtractor(PROVIDERS["anthropic"], None, None, SECRET)


def _openai() -> OpenAIExtractor:
    return OpenAIExtractor(PROVIDERS["openai"], None, None, SECRET)


def _anthropic_resp(stop: str = "end_turn", blocks: list[Any] | None = None) -> dict[str, Any]:
    blocks = blocks if blocks is not None else [{"type": "text", "text": SKILLS_JSON}]
    return {"stop_reason": stop, "content": blocks}


def _chat_resp(content: Any, refusal: Any = None) -> dict[str, Any]:
    return {"choices": [{"message": {"content": content, "refusal": refusal}}]}


def test_ollama_request_and_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    rec = install(monkeypatch, {"message": {"content": SKILLS_JSON}})
    assert _ollama().extract("job") == OK
    call = rec.last
    assert call["url"] == "http://127.0.0.1:11434/api/chat"
    assert call["payload"]["stream"] is False
    assert call["payload"]["format"]["required"] == ["skills"]
    assert call["headers"] == {}
    assert call["provider"] == "ollama"
    assert call["timeout"] == BUDGET_LOCAL_S


def test_ollama_rejects_bad_url_and_model() -> None:
    with pytest.raises(ValueError):
        OllamaExtractor(PROVIDERS["ollama"], "m", "ftp://x", None)
    with pytest.raises(ValueError):
        OllamaExtractor(PROVIDERS["ollama"], "bad model!", None, None)


def test_gemini_request_key_in_header_only(monkeypatch: pytest.MonkeyPatch) -> None:
    resp = {"candidates": [{"content": {"parts": [{"text": SKILLS_JSON}]}}]}
    rec = install(monkeypatch, resp)
    assert _gemini().extract("job") == OK
    call = rec.last
    assert call["url"].endswith("/v1beta/models/gemini-3.5-flash-lite:generateContent")
    assert "?" not in call["url"] and SECRET not in call["url"]
    assert call["headers"] == {"x-goog-api-key": SECRET}
    cfg = call["payload"]["generationConfig"]
    assert cfg["responseMimeType"] == "application/json"
    assert call["timeout"] == BUDGET_REMOTE_S


def test_gemini_bad_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    install(monkeypatch, {"candidates": []})
    with pytest.raises(ProviderError) as exc:
        _gemini().extract("job")
    assert exc.value.code == "invalid_response"


def test_anthropic_request_and_thinking_block(monkeypatch: pytest.MonkeyPatch) -> None:
    blocks = [{"type": "thinking", "thinking": "hmm"}, {"type": "text", "text": SKILLS_JSON}]
    rec = install(monkeypatch, _anthropic_resp(blocks=blocks))
    assert _anthropic().extract("job") == OK
    call = rec.last
    assert call["url"] == "https://api.anthropic.com/v1/messages"
    assert call["headers"] == {"x-api-key": SECRET, "anthropic-version": "2023-06-01"}
    body = call["payload"]
    assert body["max_tokens"] == 4096
    assert body["output_config"]["effort"] == "low"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert "temperature" not in body and "top_p" not in body


@pytest.mark.parametrize("stop", ["max_tokens", "refusal"])
def test_anthropic_bad_stop_reason(monkeypatch: pytest.MonkeyPatch, stop: str) -> None:
    install(monkeypatch, _anthropic_resp(stop))
    with pytest.raises(ProviderError) as exc:
        _anthropic().extract("job")
    assert exc.value.code == "invalid_response"


def test_openai_request(monkeypatch: pytest.MonkeyPatch) -> None:
    rec = install(monkeypatch, _chat_resp(SKILLS_JSON))
    assert _openai().extract("job") == OK
    call = rec.last
    assert call["url"] == "https://api.openai.com/v1/chat/completions"
    assert call["headers"] == {"Authorization": f"Bearer {SECRET}"}
    body = call["payload"]
    assert "max_completion_tokens" in body and "max_tokens" not in body
    js = body["response_format"]["json_schema"]
    assert js["strict"] is True and js["name"] == "skills"


def test_openai_refusal_is_error(monkeypatch: pytest.MonkeyPatch) -> None:
    install(monkeypatch, _chat_resp(None, refusal="no"))
    with pytest.raises(ProviderError) as exc:
        _openai().extract("job")
    assert exc.value.code == "invalid_response"


@pytest.mark.parametrize("make", [_ollama, _gemini, _anthropic, _openai])
def test_errors_propagate_without_key(monkeypatch: pytest.MonkeyPatch, make: Any) -> None:
    assert_error_codes(monkeypatch, make)


@pytest.mark.parametrize("make", [_ollama, _gemini, _anthropic, _openai])
def test_garbage_text_is_invalid(monkeypatch: pytest.MonkeyPatch, make: Any) -> None:
    install(monkeypatch, {"junk": json.dumps(1)})
    with pytest.raises(ProviderError) as exc:
        make().extract("job")
    assert exc.value.code == "invalid_response"


def test_key_required_and_model_validated() -> None:
    with pytest.raises(ValueError):
        OpenAIExtractor(PROVIDERS["openai"], None, None, None)
    with pytest.raises(ValueError):
        OpenAIExtractor(PROVIDERS["openai"], "a b", None, SECRET)
