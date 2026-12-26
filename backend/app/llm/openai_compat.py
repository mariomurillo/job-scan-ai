"""Generic OpenAI-compatible adapter; presets differ only by registry data and these tables."""

from typing import Any

from app.llm._common import BaseAdapter, chat_body, chat_text

# Presets whose chat completions use max_completion_tokens (max_tokens is deprecated there).
_COMPLETION_TOKENS = {"groq", "openrouter"}
# Extra body fields per preset.
_EXTRA_BODY: dict[str, dict[str, Any]] = {
    "openrouter": {"provider": {"require_parameters": True}},
}


class OpenAICompatExtractor(BaseAdapter):
    def _request(
        self, prompt: str, schema: dict[str, Any] | None = None
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        key = "max_completion_tokens" if self.name in _COMPLETION_TOKENS else "max_tokens"
        body = chat_body(self.model, prompt, self.info.json_mode, key, schema=schema)
        body.update(_EXTRA_BODY.get(self.name, {}))
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        return f"{self.base_url}/chat/completions", headers, body

    def _text(self, data: dict[str, Any]) -> str | None:
        return chat_text(data)
