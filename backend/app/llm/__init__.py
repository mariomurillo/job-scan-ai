"""Optional pluggable LLM skill extraction (disabled by default)."""

import importlib
import logging

from app.llm.base import ExtractedSkill, SkillExtractor, TextCompleter
from app.llm.none import NullExtractor
from app.llm.registry import get_provider
from app.llm.settings_store import ResolvedLlm

logger = logging.getLogger("resumatch.llm")

__all__ = ["ExtractedSkill", "SkillExtractor", "TextCompleter", "get_completer", "get_extractor"]

# registry `adapter` id -> (module, class); imported lazily.
_ADAPTERS: dict[str, tuple[str, str]] = {
    "ollama": ("app.llm.ollama", "OllamaExtractor"),
    "gemini": ("app.llm.gemini", "GeminiExtractor"),
    "anthropic": ("app.llm.anthropic", "AnthropicExtractor"),
    "openai": ("app.llm.openai", "OpenAIExtractor"),
    "openai_compat": ("app.llm.openai_compat", "OpenAICompatExtractor"),
    "azure_openai": ("app.llm.azure_openai", "AzureOpenAIExtractor"),
}


def get_extractor(resolved: ResolvedLlm) -> SkillExtractor:
    """Build the adapter for a resolved config; falls back to NullExtractor."""
    info = get_provider(resolved.provider)
    if info is None:
        logger.warning("event=provider_resolution operation=llm outcome=unknown")
        return NullExtractor()
    if info.adapter == "none" or not resolved.usable:
        return NullExtractor()
    target = _ADAPTERS.get(info.adapter)
    if target is None:
        return NullExtractor()
    try:
        cls = getattr(importlib.import_module(target[0]), target[1])
        api_key = resolved.api_key.get_secret_value() if resolved.api_key else None
        extractor: SkillExtractor = cls(
            info,
            resolved.model,
            resolved.base_url,
            api_key,
            dict(resolved.extra),
            is_local=not resolved.is_remote,
        )
    except (ImportError, AttributeError):
        logger.warning(
            "event=provider_adapter operation=llm stage=configuration outcome=unavailable"
        )
        return NullExtractor()
    except ValueError:
        # Bad model/URL/api_version etc. Log only the provider: never the message or key.
        logger.warning("event=provider_adapter operation=llm stage=configuration outcome=invalid")
        return NullExtractor()
    return extractor


def get_completer(resolved: ResolvedLlm) -> TextCompleter | None:
    """The configured adapter as a free-form completer (plan 16d); None for `none`/unusable."""
    adapter = get_extractor(resolved)
    return adapter if isinstance(adapter, TextCompleter) else None
