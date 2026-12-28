"""Anthropic adapter: POST /v1/messages with output_config json_schema."""

from typing import Any

from app.llm._common import BaseAdapter
from app.llm.errors import ProviderError
from app.llm.prompt import SKILLS_SCHEMA

API_VERSION = "2023-06-01"  # fixed on purpose
MAX_TOKENS = 4096  # thinking shares this budget (exception to MAX_OUTPUT_TOKENS)


class AnthropicExtractor(BaseAdapter):
    def _request(
        self,
        prompt: str,
        schema: dict[str, Any] | None = None,
        *,
        max_tokens: int | None = None,
        system_prompt: str | None = None,
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens or MAX_TOKENS,
            "messages": [{"role": "user", "content": prompt}],
            "output_config": {
                "effort": "low",
                "format": {"type": "json_schema", "schema": schema or SKILLS_SCHEMA},
            },
        }
        if system_prompt:
            body["system"] = system_prompt
        headers = {"x-api-key": self._api_key or "", "anthropic-version": API_VERSION}
        return f"{self.base_url}/v1/messages", headers, body

    def _text(self, data: dict[str, Any]) -> str | None:
        if data.get("stop_reason") != "end_turn":
            raise ProviderError("invalid_response")
        blocks = data.get("content")
        if not isinstance(blocks, list):
            raise ProviderError("invalid_response")
        for block in blocks:
            if isinstance(block, dict) and block.get("type") == "text":
                text = block.get("text")
                return text if isinstance(text, str) else None
        return None
