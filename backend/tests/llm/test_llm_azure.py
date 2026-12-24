from typing import Any

import pytest
from adapter_support import SECRET, SKILLS_JSON, assert_error_codes, install

from app.llm.azure_openai import AzureOpenAIExtractor
from app.llm.base import ExtractedSkill
from app.llm.errors import ProviderError
from app.llm.registry import PROVIDERS

BASE = "https://res.openai.azure.com"
RESP: dict[str, Any] = {"choices": [{"message": {"content": SKILLS_JSON}}]}


def _make(version: str | None = None) -> AzureOpenAIExtractor:
    extra = {} if version is None else {"api_version": version}
    return AzureOpenAIExtractor(PROVIDERS["azure_openai"], "my-deploy", BASE + "/", SECRET, extra)


def test_v1_path_when_api_version_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    rec = install(monkeypatch, RESP)
    assert _make().extract("job") == [ExtractedSkill(name="dbt", category="hard")]
    call = rec.last
    assert call["url"] == f"{BASE}/openai/v1/chat/completions"
    assert call["payload"]["model"] == "my-deploy"
    assert call["headers"] == {"api-key": SECRET}
    assert "max_completion_tokens" in call["payload"]
    assert call["payload"]["response_format"]["json_schema"]["strict"] is True
    assert call["provider"] == "azure_openai"


@pytest.mark.parametrize("version", ["2024-10-21", "2025-04-01-preview"])
def test_classic_path_with_api_version(monkeypatch: pytest.MonkeyPatch, version: str) -> None:
    rec = install(monkeypatch, RESP)
    _make(version).extract("job")
    call = rec.last
    assert call["url"] == (
        f"{BASE}/openai/deployments/my-deploy/chat/completions?api-version={version}"
    )
    assert "model" not in call["payload"]
    assert "Authorization" not in call["headers"]


@pytest.mark.parametrize("bad", ["x&y=1", "2024-10-21&a=b", "latest", "2024-1-1"])
def test_invalid_api_version(bad: str) -> None:
    with pytest.raises(ValueError):
        _make(bad)


def test_key_never_in_url_and_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    rec = install(monkeypatch, RESP)
    _make("2024-10-21").extract("job")
    assert SECRET not in rec.last["url"]
    assert_error_codes(monkeypatch, _make)


def test_bad_request_propagates(monkeypatch: pytest.MonkeyPatch) -> None:
    install(monkeypatch, ProviderError("bad_request"))
    with pytest.raises(ProviderError) as exc:
        _make().extract("job")
    assert exc.value.code == "bad_request"
