"""Generic OpenAI-compatible adapter; presets differ only by registry data and these tables."""

import time
from typing import Any

from app.llm import http
from app.llm._common import BaseAdapter, chat_body, chat_text
from app.llm.errors import ProviderError, budget_for

# Presets whose chat completions use max_completion_tokens (max_tokens is deprecated there).
_COMPLETION_TOKENS = {"groq", "openrouter"}
# Extra body fields per preset.
_EXTRA_BODY: dict[str, dict[str, Any]] = {
    "openrouter": {"provider": {"require_parameters": True}},
}
# OpenRouter error codes indicating an upstream model lacks strict json_schema support.
_OPENROUTER_FALLBACK_CODES = frozenset({"model_not_found", "bad_request"})
_MIN_FALLBACK_BUDGET_S = 0.5


class OpenAICompatExtractor(BaseAdapter):
    def _build_request(
        self,
        prompt: str,
        schema: dict[str, Any] | None = None,
        *,
        json_mode: str | None = None,
        include_extra: bool = True,
        max_tokens: int | None = None,
        system_prompt: str | None = None,
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        key = "max_completion_tokens" if self.name in _COMPLETION_TOKENS else "max_tokens"
        mode = self.info.json_mode if json_mode is None else json_mode
        body = chat_body(
            self.model,
            prompt,
            mode,
            key,
            max_tokens=max_tokens,
            schema=schema,
            system_prompt=system_prompt,
            temperature=0 if include_extra else None,
        )
        if include_extra:
            body.update(_EXTRA_BODY.get(self.name, {}))
            if self.name == "openrouter":
                body["reasoning"] = {"effort": "low"}
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        return f"{self.base_url}/chat/completions", headers, body

    def _request(
        self,
        prompt: str,
        schema: dict[str, Any] | None = None,
        *,
        max_tokens: int | None = None,
        system_prompt: str | None = None,
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        return self._build_request(
            prompt, schema, max_tokens=max_tokens, system_prompt=system_prompt
        )

    def _text(self, data: dict[str, Any]) -> str | None:
        return chat_text(data)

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
        deadline = time.monotonic() + budget
        try:
            data = http.post_json(url, headers, body, budget, provider=self.name)
            self.last_usage = self._usage(data)
            self._log_usage(task, self.last_usage)
            return data
        except ProviderError as exc:
            remaining = deadline - time.monotonic()
            if (
                self.name != "openrouter"
                or self.info.json_mode != "schema"
                or exc.code not in _OPENROUTER_FALLBACK_CODES
                or remaining <= _MIN_FALLBACK_BUDGET_S
            ):
                raise
            fb_url, fb_headers, fb_body = self._build_request(
                prompt,
                schema,
                json_mode="object",
                include_extra=False,
                max_tokens=max_tokens,
                system_prompt=system_prompt,
            )
            data = http.post_json(
                fb_url, fb_headers, fb_body, max(1.0, remaining), provider=self.name
            )
            self.last_usage = self._usage(data)
            self._log_usage(task, self.last_usage)
            return data
