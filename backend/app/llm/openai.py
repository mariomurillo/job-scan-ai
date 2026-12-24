"""OpenAI adapter: POST {base}/chat/completions with strict json_schema."""

from typing import Any

from app.llm._common import BaseAdapter, chat_body, chat_text


class OpenAIExtractor(BaseAdapter):
    def _request(
        self, prompt: str, schema: dict[str, Any] | None = None
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        body = chat_body(self.model, prompt, "schema", "max_completion_tokens", schema=schema)
        headers = {"Authorization": f"Bearer {self._api_key}"}
        return f"{self.base_url}/chat/completions", headers, body

    def _text(self, data: dict[str, Any]) -> str | None:
        return chat_text(data)
