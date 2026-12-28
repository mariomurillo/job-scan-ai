"""Shared base for provider adapters: constructor contract, validation, request flow."""

import logging
import re
import time
from typing import Any
from urllib.parse import urlparse

from app.llm import http
from app.llm.base import ExtractedSkill, LlmUsage
from app.llm.errors import MESSAGES, ProviderError, budget_for
from app.llm.prompt import (
    MAX_OUTPUT_TOKENS,
    MAX_TOKENS_SCAN,
    SKILLS_SCHEMA,
    SYSTEM_PROMPT,
    parse_skills,
    trim_jd_for_llm,
)
from app.llm.registry import ProviderInfo

usage_logger = logging.getLogger("resumatch.llm.usage")

_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "host.docker.internal"}
MODEL_RE = re.compile(r"^[A-Za-z0-9._:/@-]{1,100}$")
_JSON_FENCE_RE = re.compile(
    r"^\s*```(?:json)?(?:\s+|(?=[{\[]))(.*?)\s*```\s*$",
    re.IGNORECASE | re.DOTALL,
)
_REASONING_MARKERS = ("o1", "o3", "o4", "gpt-5", "gpt-6", "r1", "thinking", "reasoner", "qwq")


def is_reasoning_model(model: str) -> bool:
    """Best-effort detection of reasoning/thinking models that need different params."""
    lower = model.lower()
    base = lower.rsplit("/", 1)[-1]
    return any(marker in base for marker in _REASONING_MARKERS)


def _int_or_zero(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def parse_usage(data: dict[str, Any]) -> LlmUsage | None:
    """Parse token usage across OpenAI, OpenRouter, Gemini, Anthropic, and Ollama."""
    try:
        if not isinstance(data, dict):
            return None
        # Gemini: usageMetadata
        meta = data.get("usageMetadata")
        if isinstance(meta, dict):
            inp = _int_or_zero(meta.get("promptTokenCount"))
            out = _int_or_zero(meta.get("candidatesTokenCount"))
            reason = _int_or_zero(meta.get("thoughtsTokenCount"))
            cached = _int_or_zero(meta.get("cachedContentTokenCount"))
            total = _int_or_zero(meta.get("totalTokenCount")) or (inp + out + reason)
            return LlmUsage(
                input_tokens=inp,
                output_tokens=out,
                reasoning_tokens=reason,
                cached_tokens=cached,
                total_tokens=total,
            )
        # OpenAI / OpenRouter / Anthropic: usage
        usage = data.get("usage")
        if isinstance(usage, dict):
            if "prompt_tokens" in usage or "completion_tokens" in usage:
                inp = _int_or_zero(usage.get("prompt_tokens"))
                out = _int_or_zero(usage.get("completion_tokens"))
                comp_details = usage.get("completion_tokens_details")
                reason = (
                    _int_or_zero(comp_details.get("reasoning_tokens"))
                    if isinstance(comp_details, dict)
                    else 0
                )
                prompt_details = usage.get("prompt_tokens_details")
                cached = (
                    _int_or_zero(prompt_details.get("cached_tokens"))
                    if isinstance(prompt_details, dict)
                    else 0
                )
                total = _int_or_zero(usage.get("total_tokens")) or (inp + out)
                return LlmUsage(
                    input_tokens=inp,
                    output_tokens=out,
                    reasoning_tokens=reason,
                    cached_tokens=cached,
                    total_tokens=total,
                )
            if "input_tokens" in usage or "output_tokens" in usage:
                inp = _int_or_zero(usage.get("input_tokens"))
                out = _int_or_zero(usage.get("output_tokens"))
                cached = _int_or_zero(usage.get("cache_read_input_tokens"))
                return LlmUsage(
                    input_tokens=inp,
                    output_tokens=out,
                    reasoning_tokens=0,
                    cached_tokens=cached,
                    total_tokens=inp + out,
                )
        # Ollama: prompt_eval_count / eval_count
        if "prompt_eval_count" in data or "eval_count" in data:
            inp = _int_or_zero(data.get("prompt_eval_count"))
            out = _int_or_zero(data.get("eval_count"))
            return LlmUsage(
                input_tokens=inp,
                output_tokens=out,
                reasoning_tokens=0,
                cached_tokens=0,
                total_tokens=inp + out,
            )
    except Exception:
        return None
    return None


def strip_json_fence(text: str | None) -> str | None:
    """Strip a wrapping markdown ```json ... ``` or ``` ... ``` fence if present."""
    if not isinstance(text, str):
        return text
    match = _JSON_FENCE_RE.match(text)
    if not match:
        return text
    return match.group(1).strip()


def check_model(model: str | None) -> str:
    if not isinstance(model, str) or not MODEL_RE.fullmatch(model):
        raise ValueError("Invalid model name.")
    return model


def check_base_url(url: str | None) -> str:
    if not isinstance(url, str):
        raise ValueError("Invalid LLM URL.")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Invalid LLM URL.")
    return url.rstrip("/")


def chat_body(
    model: str,
    prompt: str,
    json_mode: str,
    tokens_key: str,
    *,
    max_tokens: int | None = None,
    schema: dict[str, Any] | None = None,
    system_prompt: str | None = None,
    temperature: float | None = None,
    reasoning_effort: str | None = None,
) -> dict[str, Any]:
    """OpenAI-style chat completions body (schema -> strict json_schema, else json_object)."""
    messages: list[dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})
    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        tokens_key: max_tokens or MAX_OUTPUT_TOKENS,
    }
    if temperature is not None and not is_reasoning_model(model):
        body["temperature"] = temperature
    if reasoning_effort is not None and is_reasoning_model(model):
        body["reasoning_effort"] = reasoning_effort
    if json_mode == "schema":
        target_schema = schema or SKILLS_SCHEMA
        raw_title = target_schema.get("title")
        schema_name = str(raw_title).strip() if raw_title else ""
        if not schema_name:
            schema_name = "skills"
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": schema_name, "strict": True, "schema": target_schema},
        }
    else:
        body["response_format"] = {"type": "json_object"}
    return body


def chat_text(data: dict[str, Any]) -> str | None:
    """Text of choices[0].message.content; a refusal is an invalid response."""
    try:
        message = data["choices"][0]["message"]
        if message.get("refusal"):
            raise ProviderError("invalid_response")
        content = message.get("content")
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ProviderError("invalid_response") from exc
    return content if isinstance(content, str) else None


class BaseAdapter:
    """Subclasses implement `_request` (url, headers, body) and `_text`."""

    def __init__(
        self,
        info: ProviderInfo,
        model: str | None,
        base_url: str | None,
        api_key: str | None,
        extra: dict[str, str] | None = None,
        *,
        is_local: bool | None = None,
    ) -> None:
        self.info = info
        self.name = info.id
        self.model = check_model(model or info.default_model)
        self.base_url = check_base_url(base_url or info.default_base_url)
        self._api_key = api_key or None
        self.extra = dict(extra or {})
        self.last_usage: LlmUsage | None = None
        if is_local is None:  # by_host: loopback / host.docker.internal; 13c may override
            host = urlparse(self.base_url).hostname
            is_local = info.locality == "local" or (
                info.locality == "by_host" and host in _LOCAL_HOSTS
            )
        self.is_local = is_local
        if info.needs_key == "required" and not self._api_key:
            raise ValueError("An API key is required.")

    def _request(
        self,
        prompt: str,
        schema: dict[str, Any] | None = None,
        *,
        max_tokens: int | None = None,
        system_prompt: str | None = None,
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        raise NotImplementedError

    def _text(self, data: dict[str, Any]) -> str | None:
        raise NotImplementedError

    def _usage(self, data: dict[str, Any]) -> LlmUsage | None:
        return parse_usage(data)

    def _log_usage(self, task: str, usage: LlmUsage | None, *, cache_hit: bool = False) -> None:
        in_tok = usage.input_tokens if usage else 0
        out_tok = usage.output_tokens if usage else 0
        reason_tok = usage.reasoning_tokens if usage else 0
        cached_tok = usage.cached_tokens if usage else 0
        provider = (
            self.name
            if self.name
            in {"openai", "azure_openai", "anthropic", "gemini", "ollama", "openai_compat"}
            else "unknown"
        )
        operation = (
            "rewrite"
            if task in {"rewrite_a", "rewrite_b", "rewrite_c"}
            else task
            if task in {"scan", "rewrite", "complete", "settings_test"}
            else "unknown"
        )
        usage_logger.info(
            "event=llm_usage operation=%s provider=%s outcome=success in_tok=%d out_tok=%d "
            "reason_tok=%d cached_tok=%d cache_hit=%d",
            operation,
            provider,
            in_tok,
            out_tok,
            reason_tok,
            cached_tok,
            1 if cache_hit else 0,
        )

    def _post(
        self,
        prompt: str,
        timeout_s: float | None = None,
        schema: dict[str, Any] | None = None,
        *,
        max_tokens: int | None = None,
        system_prompt: str | None = None,
        task: str = "complete",
    ) -> dict[str, Any]:
        url, headers, body = self._request(
            prompt, schema, max_tokens=max_tokens, system_prompt=system_prompt
        )
        budget = budget_for(self.is_local) if timeout_s is None else timeout_s
        started = time.perf_counter()
        locality = "local" if self.is_local else "remote"
        provider = (
            self.name
            if self.name
            in {"openai", "azure_openai", "anthropic", "gemini", "ollama", "openai_compat"}
            else "unknown"
        )
        operation = (
            "rewrite"
            if task in {"rewrite_a", "rewrite_b", "rewrite_c"}
            else task
            if task in {"scan", "rewrite", "complete", "settings_test"}
            else "unknown"
        )
        try:
            data = http.post_json(url, headers, body, budget, provider=self.name)
        except ProviderError as exc:
            code = exc.code if exc.code in MESSAGES else "provider_error"
            http_status = getattr(exc, "http_status", None)
            provider_code = getattr(exc, "provider_code", None)
            usage_logger.debug(
                "event=llm_request stage=http operation=%s provider=%s outcome=failed "
                "duration_ms=%d locality=%s error=%s fallback=caller "
                "http_status=%s provider_code=%s",
                operation,
                provider,
                int((time.perf_counter() - started) * 1000),
                locality,
                code,
                http_status if http_status is not None else "none",
                provider_code or "none",
            )
            raise
        except Exception:
            usage_logger.debug(
                "event=llm_request stage=http operation=%s provider=%s outcome=failed "
                "duration_ms=%d locality=%s error=internal fallback=caller",
                operation,
                provider,
                int((time.perf_counter() - started) * 1000),
                locality,
            )
            raise
        self.last_usage = self._usage(data)
        self._log_usage(task, self.last_usage)
        choice = None
        try:
            choices = data.get("choices")
            choice = choices[0] if isinstance(choices, list) and choices else None
            reason = choice.get("finish_reason") if isinstance(choice, dict) else None
        except (AttributeError, TypeError, IndexError):
            reason = None
        safe_reasons = {
            "stop",
            "length",
            "tool_calls",
            "content_filter",
            "function_call",
            "unknown",
        }
        finish_reason = reason if isinstance(reason, str) and reason in safe_reasons else "unknown"
        usage_logger.debug(
            "event=llm_request stage=http operation=%s provider=%s outcome=success "
            "duration_ms=%d locality=%s finish_reason=%s",
            operation,
            provider,
            int((time.perf_counter() - started) * 1000),
            locality,
            finish_reason,
        )
        return data

    def extract(
        self,
        job_text: str,
        timeout_s: float | None = None,
        *,
        max_tokens: int | None = None,
        task: str = "scan",
    ) -> list[ExtractedSkill]:
        trimmed = trim_jd_for_llm(job_text)
        effective_max = max_tokens or (2048 if is_reasoning_model(self.model) else MAX_TOKENS_SCAN)
        data = self._post(
            "Job description:\n" + trimmed,
            timeout_s,
            max_tokens=effective_max,
            system_prompt=SYSTEM_PROMPT,
            task=task,
        )
        return parse_skills(strip_json_fence(self._text(data)))

    def complete(
        self,
        prompt: str,
        timeout_s: float | None = None,
        *,
        schema: dict[str, Any] | None = None,
        max_tokens: int | None = None,
        system_prompt: str | None = None,
        task: str = "complete",
    ) -> str | None:
        """Send `prompt` and return the raw text answer (plan 16d). Same seam as `extract`."""
        user_prompt = prompt
        if system_prompt is None and "\n\nDATA:\n" in prompt:
            system_prompt, data_part = prompt.split("\n\nDATA:\n", 1)
            user_prompt = "DATA:\n" + data_part
        data = self._post(
            user_prompt,
            timeout_s,
            schema,
            max_tokens=max_tokens,
            system_prompt=system_prompt,
            task=task,
        )
        return strip_json_fence(self._text(data))
