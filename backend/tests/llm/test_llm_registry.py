import importlib

import pytest

from app.llm.registry import PROVIDERS

EXCEPTIONS = {"openai_compatible": "RESUMATCH_COMPAT_API_KEY"}


def test_key_env_rule_and_unique() -> None:
    seen: set[str] = set()
    for pid, p in PROVIDERS.items():
        assert p.id == pid
        if p.needs_key == "no":
            assert p.key_env is None
            continue
        assert p.key_env == EXCEPTIONS.get(pid, f"RESUMATCH_{pid.upper()}_API_KEY")
        assert p.key_env not in seen
        seen.add(p.key_env)


def test_expected_ids() -> None:
    assert set(PROVIDERS) == {
        "none", "ollama", "gemini", "anthropic", "openai", "openrouter", "mistral",
        "groq", "deepseek", "xai", "azure_openai", "openai_compatible",
    }  # fmt: skip
    assert PROVIDERS["azure_openai"].extra_fields == ["api_version"]
    assert PROVIDERS["deepseek"].json_mode == "object"


def test_default_urls_pass_guard() -> None:
    try:
        guard = importlib.import_module("app.llm.netguard").guard_url
    except ImportError:
        pytest.skip("netguard arrives with plan 13c")
    for p in PROVIDERS.values():
        if p.default_base_url:
            guard(p.default_base_url, p.id)
