"""Ollama adapter: POST {base}/api/chat with a JSON-schema `format` (needs Ollama >= 0.5)."""

from typing import Any

from app.llm._common import BaseAdapter
from app.llm.prompt import MAX_OUTPUT_TOKENS, SKILLS_SCHEMA


class OllamaExtractor(BaseAdapter):
    def _request(
        self,
        prompt: str,
        schema: dict[str, Any] | None = None,
        *,
        max_tokens: int | None = None,
        system_prompt: str | None = None,
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "format": schema or SKILLS_SCHEMA,
            "options": {"num_predict": max_tokens or MAX_OUTPUT_TOKENS, "temperature": 0},
        }
        return f"{self.base_url}/api/chat", {}, body

    def _text(self, data: dict[str, Any]) -> str | None:
        message = data.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        return content if isinstance(content, str) else None
