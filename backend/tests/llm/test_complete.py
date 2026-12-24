from typing import Any

import pytest
from adapter_support import install

from app.llm import get_extractor
from app.llm.registry import PROVIDERS
from app.llm.settings_store import ResolvedLlm

EDIT_SCHEMA = {"type": "object", "properties": {"edits": {"type": "array"}}}


def _adapter(pid: str) -> Any:
    info = PROVIDERS[pid]
    r = ResolvedLlm(
        provider=pid, model=info.default_model or "m", base_url=info.default_base_url or "",
        extra={}, api_key=None if info.needs_key == "none" else "k",  # type: ignore[arg-type]
        is_remote=info.locality == "remote", consent=True, resume_consent=True,
        source={}, usable=True, reason=None,
    )  # fmt: skip
    return get_extractor(r)


@pytest.mark.parametrize("pid", ["ollama", "gemini", "openai", "anthropic", "groq"])
def test_default_body_unchanged_and_schema_only_swaps_schema(pid: str) -> None:
    a = _adapter(pid)
    base = a._request("hello")
    assert a._request("hello", None) == base
    custom = a._request("hello", EDIT_SCHEMA)
    assert custom[0] == base[0] and custom[1] == base[1]
    assert custom[2] != base[2] or pid == "groq"
    assert "hello" in str(custom[2])


def test_complete_returns_raw_text_through_the_seam(monkeypatch: pytest.MonkeyPatch) -> None:
    rec = install(monkeypatch, {"message": {"content": '{"edits":[]}'}})
    a = _adapter("ollama")
    assert a.complete("p", schema=EDIT_SCHEMA) == '{"edits":[]}'
    assert rec.last["payload"]["format"] == EDIT_SCHEMA
