"""Tests for LLM token optimization: JD trimming, JD cache, budgets, usage parsing."""

import logging
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import Base
from app.llm._common import is_reasoning_model, parse_usage
from app.llm.anthropic import AnthropicExtractor
from app.llm.base import ExtractedSkill
from app.llm.errors import ProviderError
from app.llm.gemini import GeminiExtractor
from app.llm.keys import KeyStore
from app.llm.ollama import OllamaExtractor
from app.llm.openai import OpenAIExtractor
from app.llm.openai_compat import OpenAICompatExtractor
from app.llm.prompt import MAX_JD_CHARS, MAX_TOKENS_SCAN, SYSTEM_PROMPT, trim_jd_for_llm
from app.llm.registry import PROVIDERS
from app.llm.settings_store import ResolvedLlm
from app.services.scan_service import _extract_llm


class TestTrimJdForLlm:
    def test_strips_boilerplate_and_keeps_requirements(self) -> None:
        jd = (
            "Requirements:\n"
            "- 5+ years Python and SQL\n"
            "- Experience with AWS and Docker\n\n"
            "Benefits & Perks:\n"
            "- Unlimited PTO, 401k match, dental\n\n"
            "Equal Opportunity Employer\n"
            "We are proud to be an equal opportunity workplace.\n\n"
            "How to Apply:\n"
            "Submit your resume on our portal."
        )
        trimmed = trim_jd_for_llm(jd)
        assert "Python and SQL" in trimmed
        assert "AWS and Docker" in trimmed
        assert "Unlimited PTO" not in trimmed
        assert "equal opportunity workplace" not in trimmed
        assert "Submit your resume" not in trimmed

    def test_drops_long_nontechnical_about_us(self) -> None:
        long_about = "We build delightful moments for families everywhere. " * 20
        jd = f"About Us:\n{long_about}\n\nQualifications:\n- Rust and Kubernetes"
        trimmed = trim_jd_for_llm(jd)
        assert "delightful moments" not in trimmed
        assert "Rust and Kubernetes" in trimmed

    def test_enforces_max_chars_for_unstructured_text(self) -> None:
        raw = "x" * 50_000
        trimmed = trim_jd_for_llm(raw, MAX_JD_CHARS)
        assert trimmed == "x" * MAX_JD_CHARS


class TestJdCache:
    def _make_session(self) -> Session:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        return Session(engine)

    def _resolved(self, provider: str = "openai", model: str = "gpt-4o-mini") -> ResolvedLlm:
        return ResolvedLlm(
            provider=provider,
            model=model,
            base_url="https://api.openai.com/v1",
            extra={},
            api_key="sk-test",
            is_remote=True,
            consent=True,
            source={"provider": "db", "model": "db", "base_url": "default"},
            usable=True,
            reason=None,
        )

    def test_cache_hit_skips_extractor_and_misses_on_model_or_provider_change(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        db = self._make_session()
        fake = MagicMock()
        fake.name = "openai"
        fake.extract.return_value = [ExtractedSkill(name="Python", category="hard")]

        caplog.set_level(logging.INFO, logger="resumatch.llm.usage")
        with (
            patch("app.services.scan_service.resolve", return_value=self._resolved("openai", "m1")),
            patch("app.services.scan_service.get_extractor", return_value=fake),
        ):
            rec1, warn1 = _extract_llm(db, Settings(), KeyStore({}), "Need Python")
            rec2, warn2 = _extract_llm(db, Settings(), KeyStore({}), "Need Python")

        assert rec1 == rec2
        assert warn1 == ["llm:openai"]
        assert warn2 == ["llm:openai"]
        assert fake.extract.call_count == 1
        assert any("cache_hit=1" in r.message for r in caplog.records)

        # Model change -> cache miss
        with (
            patch("app.services.scan_service.resolve", return_value=self._resolved("openai", "m2")),
            patch("app.services.scan_service.get_extractor", return_value=fake),
        ):
            _extract_llm(db, Settings(), KeyStore({}), "Need Python")
        assert fake.extract.call_count == 2

        # Provider change -> cache miss
        fake.name = "anthropic"
        with (
            patch(
                "app.services.scan_service.resolve",
                return_value=self._resolved("anthropic", "m2"),
            ),
            patch("app.services.scan_service.get_extractor", return_value=fake),
        ):
            _extract_llm(db, Settings(), KeyStore({}), "Need Python")
        assert fake.extract.call_count == 3


class TestAdapterBudgetsAndSystemSplit:
    def test_openai_non_reasoning_and_reasoning(self) -> None:
        info = PROVIDERS["openai"]
        std = OpenAIExtractor(info, "gpt-4o-mini", None, "sk-test")
        _, _, body = std._request("jd", max_tokens=MAX_TOKENS_SCAN, system_prompt=SYSTEM_PROMPT)
        assert body["max_completion_tokens"] == MAX_TOKENS_SCAN
        assert body["temperature"] == 0
        assert "reasoning_effort" not in body
        assert body["messages"][0] == {"role": "system", "content": SYSTEM_PROMPT}

        rsn = OpenAIExtractor(info, "o4-mini", None, "sk-test")
        assert is_reasoning_model("o4-mini")
        _, _, rbody = rsn._request("jd", max_tokens=2048, system_prompt=SYSTEM_PROMPT)
        assert rbody["max_completion_tokens"] == 2048
        assert "temperature" not in rbody
        assert rbody["reasoning_effort"] == "low"

    def test_openrouter_reasoning_and_fallback_strips_it(self) -> None:
        info = PROVIDERS["openrouter"]
        adapter = OpenAICompatExtractor(info, "openai/gpt-4o-mini", None, "sk-or-test")
        _, _, body = adapter._request("jd", max_tokens=512, system_prompt="sys")
        assert body["reasoning"] == {"effort": "low"}
        assert body["messages"][0] == {"role": "system", "content": "sys"}
        assert body["max_completion_tokens"] == 512

        calls: list[dict] = []

        def fake_post(url, headers, payload, timeout, *, provider):
            calls.append(payload)
            if len(calls) == 1:
                raise ProviderError("bad_request")
            return {
                "choices": [{"message": {"content": '{"skills":[]}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }

        with patch("app.llm.openai_compat.http.post_json", side_effect=fake_post):
            adapter._post("jd", timeout_s=5.0, max_tokens=512, system_prompt="sys", task="scan")

        assert len(calls) == 2
        assert "reasoning" in calls[0]
        assert "reasoning" not in calls[1]
        assert adapter.last_usage is not None
        assert adapter.last_usage.total_tokens == 15

    def test_gemini_25_flash_disables_thinking_and_sets_system_instruction(self) -> None:
        info = PROVIDERS["gemini"]
        adapter = GeminiExtractor(info, "gemini-2.5-flash", None, "g-test")
        _, _, body = adapter._request("jd", max_tokens=384, system_prompt="sys")
        assert body["generationConfig"]["maxOutputTokens"] == 384
        assert body["generationConfig"]["thinkingConfig"] == {"thinkingBudget": 0}
        assert body["systemInstruction"] == {"parts": [{"text": "sys"}]}

    def test_anthropic_sets_system_without_temperature(self) -> None:
        info = PROVIDERS["anthropic"]
        adapter = AnthropicExtractor(info, "claude-sonnet-4-20250514", None, "a-test")
        _, _, body = adapter._request("jd", max_tokens=512, system_prompt="sys")
        assert body["max_tokens"] == 512
        assert body["system"] == "sys"
        assert "temperature" not in body
        assert "top_p" not in body

    def test_ollama_sets_num_predict_and_system_message(self) -> None:
        info = PROVIDERS["ollama"]
        adapter = OllamaExtractor(info, "llama3.2", "http://localhost:11434", None)
        _, _, body = adapter._request("jd", max_tokens=512, system_prompt="sys")
        assert body["options"]["num_predict"] == 512
        assert body["messages"][0] == {"role": "system", "content": "sys"}

    def test_complete_auto_splits_on_data_marker(self) -> None:
        info = PROVIDERS["openai"]
        adapter = OpenAIExtractor(info, "gpt-4o-mini", None, "sk-test")
        captured: list[dict] = []

        def fake_post(url, headers, payload, timeout, *, provider):
            captured.append(payload)
            return {"choices": [{"message": {"content": '{"ok":true}'}}]}

        with patch("app.llm._common.http.post_json", side_effect=fake_post):
            adapter.complete("SYSTEM RULES\n\nDATA:\nsecret user resume")

        assert captured[0]["messages"] == [
            {"role": "system", "content": "SYSTEM RULES"},
            {"role": "user", "content": "DATA:\nsecret user resume"},
        ]


class TestParseUsageAndLogging:
    def test_parse_usage_all_providers_and_missing(self) -> None:
        openai_u = parse_usage(
            {
                "usage": {
                    "prompt_tokens": 100,
                    "completion_tokens": 40,
                    "total_tokens": 140,
                    "completion_tokens_details": {"reasoning_tokens": 10},
                    "prompt_tokens_details": {"cached_tokens": 50},
                }
            }
        )
        assert openai_u is not None
        assert (
            openai_u.input_tokens,
            openai_u.output_tokens,
            openai_u.reasoning_tokens,
            openai_u.cached_tokens,
            openai_u.total_tokens,
        ) == (100, 40, 10, 50, 140)

        gemini_u = parse_usage(
            {
                "usageMetadata": {
                    "promptTokenCount": 80,
                    "candidatesTokenCount": 20,
                    "thoughtsTokenCount": 5,
                    "cachedContentTokenCount": 30,
                    "totalTokenCount": 105,
                }
            }
        )
        assert gemini_u is not None
        assert gemini_u.reasoning_tokens == 5
        assert gemini_u.cached_tokens == 30
        assert gemini_u.total_tokens == 105

        anth_u = parse_usage(
            {"usage": {"input_tokens": 60, "output_tokens": 15, "cache_read_input_tokens": 20}}
        )
        assert anth_u is not None
        assert anth_u.input_tokens == 60
        assert anth_u.cached_tokens == 20
        assert anth_u.total_tokens == 75

        ollama_u = parse_usage({"prompt_eval_count": 12, "eval_count": 8})
        assert ollama_u is not None
        assert ollama_u.total_tokens == 20

        assert parse_usage({}) is None
        assert parse_usage({"usage": "bad"}) is None

    def test_usage_log_contains_no_pii(self, caplog: pytest.LogCaptureFixture) -> None:
        info = PROVIDERS["openai"]
        adapter = OpenAIExtractor(info, "gpt-4o-mini", None, "sk-super-secret")
        caplog.set_level(logging.INFO, logger="resumatch.llm.usage")

        def fake_post(url, headers, payload, timeout, *, provider):
            return {
                "choices": [{"message": {"content": '{"skills":[]}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
            }

        with patch("app.llm._common.http.post_json", side_effect=fake_post):
            adapter.extract("Jane Doe jane.doe@example.com 555-123-4567 Python")

        assert len(caplog.records) == 1
        msg = caplog.records[0].message
        assert "event=llm_usage operation=scan provider=openai" in msg
        assert "gpt-4o-mini" not in msg
        assert "in_tok=10 out_tok=2 reason_tok=0 cached_tok=0 cache_hit=0" in msg
        assert "Jane Doe" not in msg
        assert "jane.doe@example.com" not in msg
        assert "sk-super-secret" not in msg
