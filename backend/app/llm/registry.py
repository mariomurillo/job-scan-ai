"""Single source of provider metadata. Models and URLs are constants here only."""

from typing import Literal

from pydantic import BaseModel

Adapter = Literal[
    "none", "ollama", "gemini", "anthropic", "openai", "openai_compat", "azure_openai"
]


class ProviderInfo(BaseModel):
    id: str
    label: str
    adapter: Adapter
    locality: Literal["local", "remote", "by_host"]  # by_host: decided by URL (13c)
    needs_key: Literal["no", "optional", "required"]
    key_env: str | None = None
    default_model: str | None = None
    default_base_url: str | None = None
    base_url_editable: bool = False
    json_mode: Literal["schema", "object", "native"] = "schema"
    extra_fields: list[str] = []
    privacy_note: str = ""
    key_help_url: str | None = None


_REMOTE_NOTE = "The job description text is sent to this provider."
_LOCAL_NOTE = "Runs on your machine; nothing leaves it unless the URL points elsewhere."


def _remote(
    pid: str,
    label: str,
    model: str | None,
    url: str | None,
    *,
    adapter: Adapter = "openai_compat",
    json_mode: Literal["schema", "object", "native"] = "schema",
    editable: bool = False,
    extra: list[str] | None = None,
    help_url: str | None = None,
) -> ProviderInfo:
    return ProviderInfo(
        id=pid,
        label=label,
        adapter=adapter,
        locality="remote",
        needs_key="required",
        key_env=f"RESUMATCH_{pid.upper()}_API_KEY",
        default_model=model,
        default_base_url=url,
        base_url_editable=editable,
        json_mode=json_mode,
        extra_fields=extra or [],
        privacy_note=_REMOTE_NOTE,
        key_help_url=help_url,
    )


_LIST: list[ProviderInfo] = [
    ProviderInfo(
        id="none",
        label="Disabled",
        adapter="none",
        locality="local",
        needs_key="no",
        json_mode="native",
        privacy_note="Nothing is sent anywhere.",
    ),
    ProviderInfo(
        id="ollama",
        label="Ollama (local)",
        adapter="ollama",
        locality="by_host",
        needs_key="no",
        default_model="llama3.2",
        default_base_url="http://127.0.0.1:11434",
        base_url_editable=True,
        json_mode="native",
        privacy_note=_LOCAL_NOTE,
    ),
    _remote(
        "gemini",
        "Google Gemini",
        "gemini-3.5-flash-lite",
        "https://generativelanguage.googleapis.com",
        adapter="gemini",
        json_mode="native",
        help_url="https://aistudio.google.com/apikey",
    ),
    _remote(
        "anthropic",
        "Anthropic Claude",
        "claude-haiku-5-5",
        "https://api.anthropic.com",
        adapter="anthropic",
        json_mode="native",
        help_url="https://console.anthropic.com/settings/keys",
    ),
    _remote(
        "openai",
        "OpenAI",
        "gpt-6-luna",
        "https://api.openai.com/v1",
        adapter="openai",
        help_url="https://platform.openai.com/api-keys",
    ),
    _remote(
        "openrouter",
        "OpenRouter",
        None,
        "https://openrouter.ai/api/v1",
        help_url="https://openrouter.ai/keys",
    ),
    _remote(
        "mistral",
        "Mistral AI",
        "mistral-small-latest",
        "https://api.mistral.ai/v1",
        help_url="https://console.mistral.ai/api-keys",
    ),
    _remote(
        "groq",
        "Groq",
        "openai/gpt-oss-20b",
        "https://api.groq.com/openai/v1",
        help_url="https://console.groq.com/keys",
    ),
    _remote(
        "deepseek",
        "DeepSeek",
        "deepseek-flash",
        "https://api.deepseek.com",
        json_mode="object",
        help_url="https://platform.deepseek.com/api_keys",
    ),
    _remote(
        "xai",
        "xAI Grok",
        "grok-4.20-0309-non-reasoning",
        "https://api.grok.com/v1",
        help_url="https://console.x.ai",
    ),
    _remote(
        "azure_openai",
        "Azure OpenAI",
        None,
        None,
        adapter="azure_openai",
        editable=True,
        extra=["api_version"],
    ),
    ProviderInfo(
        id="openai_compatible",
        label="OpenAI-compatible",
        adapter="openai_compat",
        locality="by_host",
        needs_key="optional",
        key_env="RESUMATCH_COMPAT_API_KEY",
        base_url_editable=True,
        json_mode="object",
        privacy_note="Sent to the URL you configure; remote hosts require consent.",
    ),
]

PROVIDERS: dict[str, ProviderInfo] = {p.id: p for p in _LIST}


def get_provider(provider_id: str) -> ProviderInfo | None:
    return PROVIDERS.get(provider_id)
