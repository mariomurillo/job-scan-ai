"""Shared base for provider adapters: constructor contract, validation, request flow."""

import re
from typing import Any
from urllib.parse import urlparse

from app.llm import http
from app.llm.base import ExtractedSkill
from app.llm.errors import ProviderError, budget_for
from app.llm.prompt import MAX_OUTPUT_TOKENS, SKILLS_SCHEMA, build_prompt, parse_skills
from app.llm.registry import ProviderInfo

_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "host.docker.internal"}
MODEL_RE = re.compile(r"^[A-Za-z0-9._:/@-]{1,100}$")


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
) -> dict[str, Any]:
    """OpenAI-style chat completions body (schema -> strict json_schema, else json_object)."""
    body: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        tokens_key: max_tokens or MAX_OUTPUT_TOKENS,
    }
    if json_mode == "schema":
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "skills", "strict": True, "schema": schema or SKILLS_SCHEMA},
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
        if is_local is None:  # by_host: loopback / host.docker.internal; 13c may override
            host = urlparse(self.base_url).hostname
            is_local = info.locality == "local" or (
                info.locality == "by_host" and host in _LOCAL_HOSTS
            )
        self.is_local = is_local
        if info.needs_key == "required" and not self._api_key:
            raise ValueError("An API key is required.")

    def _request(
        self, prompt: str, schema: dict[str, Any] | None = None
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        raise NotImplementedError

    def _text(self, data: dict[str, Any]) -> str | None:
        raise NotImplementedError

    def extract(self, job_text: str, timeout_s: float | None = None) -> list[ExtractedSkill]:
        import logging
        logger = logging.getLogger("resumatch.llm.debug")
        prompt = build_prompt(job_text)
        logger.info(f"[LLM DEBUG] Sending request to {self.name} with prompt length: {len(prompt)}")
        url, headers, body = self._request(prompt)
        budget = budget_for(self.is_local) if timeout_s is None else timeout_s
        logger.info(f"[LLM DEBUG] Request URL: {url}")
        logger.debug(f"[LLM DEBUG] Request headers: {headers}")
        logger.debug(f"[LLM DEBUG] Request body preview: {str(body)[:200]}...")
        try:
            data = http.post_json(url, headers, body, budget, provider=self.name)
            logger.info(f"[LLM DEBUG] Response received, keys: {list(data.keys()) if isinstance(data, dict) else 'Not a dict'}")
            if isinstance(data, dict) and "choices" in data:
                choice = data["choices"][0] if data["choices"] else {}
                message = choice.get("message", {})
                content = message.get("content")
                finish_reason = choice.get("finish_reason")
                logger.info(f"[LLM DEBUG] Finish reason: {finish_reason}, Content type: {type(content)}, Content length: {len(content) if content else 0}")
                if content is None:
                    logger.warning(f"[LLM DEBUG] Content is None! Full response: {data}")
            text_result = self._text(data)
            logger.info(f"[LLM DEBUG] Text result length: {len(text_result) if text_result else 0}")
            if text_result and len(text_result) < 100:
                logger.warning(f"[LLM DEBUG] Short text result: {text_result}")
            return parse_skills(text_result)
        except Exception as e:
            logger.error(f"[LLM DEBUG] Extract failed with error: {type(e).__name__}: {e}", exc_info=True)
            raise

    def complete(
        self, prompt: str, timeout_s: float | None = None, *, schema: dict[str, Any] | None = None
    ) -> str | None:
        """Send `prompt` and return the raw text answer (plan 16d). Same seam as `extract`."""
        url, headers, body = self._request(prompt, schema)
        budget = budget_for(self.is_local) if timeout_s is None else timeout_s
        data = http.post_json(url, headers, body, budget, provider=self.name)
        return self._text(data)
