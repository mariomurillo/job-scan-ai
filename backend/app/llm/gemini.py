"""Gemini adapter: generateContent with the key in the x-goog-api-key header (never ?key=)."""

from typing import Any

from app.llm._common import BaseAdapter
from app.llm.errors import ProviderError
from app.llm.prompt import MAX_OUTPUT_TOKENS, SKILLS_SCHEMA

# Unconfirmed against current docs (they show the Interactions API); see plan 13a2.
SCHEMA_FIELD = "responseJsonSchema"


class GeminiExtractor(BaseAdapter):
    def _request(
        self,
        prompt: str,
        schema: dict[str, Any] | None = None,
        *,
        max_tokens: int | None = None,
        system_prompt: str | None = None,
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        gen_config: dict[str, Any] = {
            "responseMimeType": "application/json",
            SCHEMA_FIELD: schema or SKILLS_SCHEMA,
            "maxOutputTokens": max_tokens or MAX_OUTPUT_TOKENS,
            "temperature": 0,
        }
        if "2.5-flash" in self.model.lower():
            gen_config["thinkingConfig"] = {"thinkingBudget": 0}
        body: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": gen_config,
        }
        if system_prompt:
            body["systemInstruction"] = {"parts": [{"text": system_prompt}]}
        url = f"{self.base_url}/v1beta/models/{self.model}:generateContent"
        return url, {"x-goog-api-key": self._api_key or ""}, body

    def _text(self, data: dict[str, Any]) -> str | None:
        try:
            parts = data["candidates"][0]["content"]["parts"]
            texts = [p["text"] for p in parts if isinstance(p, dict) and "text" in p]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("invalid_response") from exc
        if not texts or not all(isinstance(t, str) for t in texts):
            return None
        return "".join(texts)
