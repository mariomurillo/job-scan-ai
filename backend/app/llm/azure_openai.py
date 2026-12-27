"""Azure OpenAI adapter: `api-key` header; v1 path, or classic path with api-version."""

import re
from typing import Any

from app.llm._common import BaseAdapter, chat_body, chat_text
from app.llm.registry import ProviderInfo

API_VERSION_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(-preview)?$")


class AzureOpenAIExtractor(BaseAdapter):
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
        super().__init__(info, model, base_url, api_key, extra, is_local=is_local)
        version = self.extra.get("api_version", "")
        if version and not API_VERSION_RE.fullmatch(version):
            raise ValueError("Invalid api_version.")
        self.api_version = version

    def _request(
        self,
        prompt: str,
        schema: dict[str, Any] | None = None,
        *,
        max_tokens: int | None = None,
        system_prompt: str | None = None,
    ) -> tuple[str, dict[str, str], dict[str, Any]]:
        body = chat_body(
            self.model,
            prompt,
            "schema",
            "max_completion_tokens",
            max_tokens=max_tokens,
            schema=schema,
            system_prompt=system_prompt,
            temperature=0,
        )
        headers = {"api-key": self._api_key or ""}
        if not self.api_version:
            return f"{self.base_url}/openai/v1/chat/completions", headers, body
        body.pop("model")  # the deployment is in the path
        url = (
            f"{self.base_url}/openai/deployments/{self.model}/chat/completions"
            f"?api-version={self.api_version}"
        )
        return url, headers, body

    def _text(self, data: dict[str, Any]) -> str | None:
        return chat_text(data)
