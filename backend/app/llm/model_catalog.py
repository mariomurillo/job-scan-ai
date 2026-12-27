"""Curated model catalogs, live provider model fetching, and in-memory TTL cache."""

from __future__ import annotations

import threading
import time
from typing import Literal

from pydantic import BaseModel

from app.llm import http
from app.llm._common import MODEL_RE
from app.llm.errors import ProviderError
from app.llm.settings_store import ResolvedLlm

Tier = Literal["fast", "balanced", "quality"]


class ModelOption(BaseModel):
    id: str
    label: str
    tier: Tier = "balanced"
    recommended: bool = False
    supports_json_schema: bool = True
    is_reasoning: bool = False
    context_length: int | None = None


class ProviderModelsResult(BaseModel):
    provider: str
    source: Literal["curated", "live", "curated_fallback"]
    supports_refresh: bool
    warning: str | None = None
    models: list[ModelOption]


CURATED_MODELS: dict[str, list[ModelOption]] = {
    "gemini": [
        ModelOption(
            id="gemini-2.5-flash",
            label="Gemini 2.5 Flash",
            tier="fast",
            recommended=True,
            context_length=1048576,
        ),
        ModelOption(
            id="gemini-2.5-flash-lite",
            label="Gemini 2.5 Flash-Lite",
            tier="fast",
            recommended=True,
            context_length=1048576,
        ),
        ModelOption(
            id="gemini-2.5-pro",
            label="Gemini 2.5 Pro",
            tier="quality",
            is_reasoning=True,
            context_length=1048576,
        ),
        ModelOption(
            id="gemini-2.0-flash",
            label="Gemini 2.0 Flash",
            tier="fast",
            context_length=1048576,
        ),
    ],
    "openai": [
        ModelOption(
            id="gpt-4.1-mini",
            label="GPT-4.1 mini",
            tier="fast",
            recommended=True,
            context_length=1048576,
        ),
        ModelOption(
            id="gpt-4.1-nano",
            label="GPT-4.1 nano",
            tier="fast",
            recommended=True,
            context_length=1048576,
        ),
        ModelOption(
            id="gpt-4.1",
            label="GPT-4.1",
            tier="balanced",
            context_length=1048576,
        ),
        ModelOption(
            id="gpt-4o-mini",
            label="GPT-4o mini",
            tier="fast",
            context_length=128000,
        ),
        ModelOption(
            id="gpt-4o",
            label="GPT-4o",
            tier="balanced",
            context_length=128000,
        ),
        ModelOption(
            id="o4-mini",
            label="o4-mini",
            tier="quality",
            is_reasoning=True,
            context_length=200000,
        ),
    ],
    "openrouter": [
        ModelOption(
            id="google/gemini-2.5-flash",
            label="Google: Gemini 2.5 Flash",
            tier="fast",
            recommended=True,
            context_length=1048576,
        ),
        ModelOption(
            id="google/gemini-2.5-flash-lite",
            label="Google: Gemini 2.5 Flash-Lite",
            tier="fast",
            recommended=True,
            context_length=1048576,
        ),
        ModelOption(
            id="openai/gpt-4.1-mini",
            label="OpenAI: GPT-4.1 mini",
            tier="fast",
            recommended=True,
            context_length=1048576,
        ),
        ModelOption(
            id="anthropic/claude-haiku-4.5",
            label="Anthropic: Claude Haiku 4.5",
            tier="fast",
            recommended=True,
            context_length=200000,
        ),
        ModelOption(
            id="anthropic/claude-sonnet-4.5",
            label="Anthropic: Claude Sonnet 4.5",
            tier="quality",
            context_length=200000,
        ),
        ModelOption(
            id="meta-llama/llama-3.3-70b-instruct",
            label="Meta: Llama 3.3 70B Instruct",
            tier="balanced",
            context_length=131072,
        ),
        ModelOption(
            id="deepseek/deepseek-chat-v3-0324",
            label="DeepSeek: Chat V3 0324",
            tier="fast",
            context_length=131072,
        ),
    ],
    "anthropic": [
        ModelOption(
            id="claude-haiku-4-5",
            label="Claude Haiku 4.5",
            tier="fast",
            recommended=True,
            context_length=200000,
        ),
        ModelOption(
            id="claude-sonnet-4-5",
            label="Claude Sonnet 4.5",
            tier="quality",
            context_length=200000,
        ),
    ],
    "ollama": [
        ModelOption(id="llama3.2", label="Llama 3.2", tier="fast", recommended=True),
        ModelOption(id="qwen2.5:7b", label="Qwen 2.5 7B", tier="fast"),
        ModelOption(id="llama3.1:8b", label="Llama 3.1 8B", tier="balanced"),
    ],
    "openai_compatible": [],
}

REFRESHABLE_PROVIDERS = frozenset({"openrouter", "openai", "gemini", "ollama", "openai_compatible"})

CACHE_TTL_S = 900.0
MAX_CACHE_ENTRIES = 32

_cache_lock = threading.Lock()
_cache: dict[tuple[str, str, bool], tuple[float, list[ModelOption]]] = {}

_OPENROUTER_SKIP = ("embed", "whisper", "tts", "dall-e", "moderation")
_OPENAI_CHAT_PREFIXES = ("gpt-", "o1", "o3", "o4", "chatgpt-")
_OPENAI_SKIP = (
    "embed",
    "audio",
    "realtime",
    "transcribe",
    "tts",
    "image",
    "whisper",
    "search",
    "instruct",
)


def clear_cache() -> None:
    """Clear the in-memory live model catalog cache."""
    with _cache_lock:
        _cache.clear()


def _secret_value(resolved: ResolvedLlm) -> str | None:
    if resolved.api_key is None:
        return None
    val = resolved.api_key.get_secret_value()
    return val or None


def _curated_map(provider_id: str) -> dict[str, ModelOption]:
    return {m.id: m for m in CURATED_MODELS.get(provider_id, [])}


def _sort_models(provider_id: str, models: list[ModelOption]) -> list[ModelOption]:
    curated_order = {
        m.id: idx for idx, m in enumerate(CURATED_MODELS.get(provider_id, [])) if m.recommended
    }
    return sorted(
        models,
        key=lambda m: (
            0 if m.id in curated_order else 1,
            curated_order.get(m.id, 0),
            m.id.lower(),
        ),
    )


def _merge_curated(
    model_id: str,
    curated: dict[str, ModelOption],
    *,
    label: str | None = None,
    tier: Tier = "balanced",
    supports_json_schema: bool = True,
    is_reasoning: bool = False,
    context_length: int | None = None,
) -> ModelOption:
    base = curated.get(model_id)
    if base is not None:
        return base.model_copy(
            update={
                "context_length": context_length
                if context_length is not None
                else base.context_length,
                "supports_json_schema": supports_json_schema,
            }
        )
    return ModelOption(
        id=model_id,
        label=label or model_id,
        tier=tier,
        recommended=False,
        supports_json_schema=supports_json_schema,
        is_reasoning=is_reasoning,
        context_length=context_length,
    )


def _is_reasoning_openai(model_id: str) -> bool:
    low = model_id.lower()
    return low.startswith(("o1", "o3", "o4"))


def _fetch_openrouter(base_url: str, api_key: str | None, timeout_s: float) -> list[ModelOption]:
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    data = http.get_json(f"{base_url}/models", headers, timeout_s, provider="openrouter")
    items = data.get("data")
    if not isinstance(items, list):
        raise ProviderError("invalid_response")
    curated = _curated_map("openrouter")
    out: list[ModelOption] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        mid = item.get("id")
        if not isinstance(mid, str) or not MODEL_RE.match(mid) or mid in seen:
            continue
        low = mid.lower()
        if any(tok in low for tok in _OPENROUTER_SKIP):
            continue
        arch = item.get("architecture")
        if isinstance(arch, dict):
            output_mods = arch.get("output_modalities")
            if isinstance(output_mods, list) and "text" not in output_mods:
                continue
        supported_params = item.get("supported_parameters") or []
        supports_json_schema = (
            isinstance(supported_params, list) and "structured_outputs" in supported_params
        )
        ctx = item.get("context_length")
        ctx_len = ctx if isinstance(ctx, int) and not isinstance(ctx, bool) else None
        raw_name = item.get("name")
        label = raw_name if isinstance(raw_name, str) and raw_name.strip() else mid
        seen.add(mid)
        out.append(
            _merge_curated(
                mid,
                curated,
                label=label,
                supports_json_schema=supports_json_schema,
                context_length=ctx_len,
            )
        )
    return _sort_models("openrouter", out)


def _fetch_openai_like(
    provider_id: str, base_url: str, api_key: str | None, timeout_s: float
) -> list[ModelOption]:
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    data = http.get_json(f"{base_url}/models", headers, timeout_s, provider=provider_id)
    items = data.get("data")
    if not isinstance(items, list):
        raise ProviderError("invalid_response")
    curated = _curated_map(provider_id)
    out: list[ModelOption] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        mid = item.get("id")
        if not isinstance(mid, str) or not MODEL_RE.match(mid) or mid in seen:
            continue
        low = mid.lower()
        if provider_id == "openai":
            if not low.startswith(_OPENAI_CHAT_PREFIXES):
                continue
            if any(tok in low for tok in _OPENAI_SKIP):
                continue
        else:
            if "embed" in low:
                continue
        seen.add(mid)
        out.append(
            _merge_curated(
                mid,
                curated,
                label=mid,
                is_reasoning=_is_reasoning_openai(mid),
                supports_json_schema=(provider_id == "openai"),
            )
        )
    return _sort_models(provider_id, out)


def _fetch_gemini(base_url: str, api_key: str | None, timeout_s: float) -> list[ModelOption]:
    headers = {"x-goog-api-key": api_key} if api_key else {}
    data = http.get_json(f"{base_url}/v1beta/models", headers, timeout_s, provider="gemini")
    items = data.get("models")
    if not isinstance(items, list):
        raise ProviderError("invalid_response")
    curated = _curated_map("gemini")
    out: list[ModelOption] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        methods = item.get("supportedGenerationMethods") or []
        if not isinstance(methods, list) or "generateContent" not in methods:
            continue
        raw_name = item.get("name")
        if not isinstance(raw_name, str):
            continue
        mid = raw_name.removeprefix("models/")
        if not MODEL_RE.match(mid) or mid in seen:
            continue
        display_name = item.get("displayName")
        label = display_name if isinstance(display_name, str) and display_name.strip() else mid
        ctx = item.get("inputTokenLimit")
        ctx_len = ctx if isinstance(ctx, int) and not isinstance(ctx, bool) else None
        low = mid.lower()
        is_reasoning = "2.5-pro" in low or "thinking" in low
        seen.add(mid)
        out.append(
            _merge_curated(
                mid,
                curated,
                label=label,
                is_reasoning=is_reasoning,
                context_length=ctx_len,
            )
        )
    return _sort_models("gemini", out)


def _fetch_ollama(base_url: str, timeout_s: float) -> list[ModelOption]:
    data = http.get_json(f"{base_url}/api/tags", {}, timeout_s, provider="ollama")
    items = data.get("models")
    if not isinstance(items, list):
        raise ProviderError("invalid_response")
    curated = _curated_map("ollama")
    out: list[ModelOption] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        mid = item.get("name")
        if not isinstance(mid, str) or not MODEL_RE.match(mid) or mid in seen:
            continue
        seen.add(mid)
        out.append(_merge_curated(mid, curated, label=mid))
    return _sort_models("ollama", out)


def fetch_live_models(
    provider_id: str,
    resolved: ResolvedLlm,
    timeout_s: float = 10.0,
) -> list[ModelOption]:
    """Fetch available models live from a supported provider endpoint."""
    base_url = resolved.base_url.rstrip("/")
    api_key = _secret_value(resolved)
    if provider_id == "openrouter":
        return _fetch_openrouter(base_url, api_key, timeout_s)
    if provider_id in ("openai", "openai_compatible"):
        return _fetch_openai_like(provider_id, base_url, api_key, timeout_s)
    if provider_id == "gemini":
        return _fetch_gemini(base_url, api_key, timeout_s)
    if provider_id == "ollama":
        return _fetch_ollama(base_url, timeout_s)
    raise ProviderError("invalid_response")


def _cache_get(key: tuple[str, str, bool]) -> list[ModelOption] | None:
    now = time.monotonic()
    with _cache_lock:
        entry = _cache.get(key)
        if entry is None:
            return None
        ts, models = entry
        if now - ts >= CACHE_TTL_S:
            _cache.pop(key, None)
            return None
        return list(models)


def _cache_set(key: tuple[str, str, bool], models: list[ModelOption]) -> None:
    now = time.monotonic()
    with _cache_lock:
        if key not in _cache and len(_cache) >= MAX_CACHE_ENTRIES:
            oldest_key = min(_cache, key=lambda k: _cache[k][0])
            _cache.pop(oldest_key, None)
        _cache[key] = (now, list(models))


def get_provider_models(
    provider_id: str,
    resolved: ResolvedLlm,
    *,
    refresh: bool = False,
) -> ProviderModelsResult:
    """Return curated or cached/live models for `provider_id`.

    Never makes a network call unless `refresh=True`.
    """
    curated = list(CURATED_MODELS.get(provider_id, []))
    supports_refresh = provider_id in REFRESHABLE_PROVIDERS
    base_url = resolved.base_url.rstrip("/")
    has_key = _secret_value(resolved) is not None
    cache_key = (provider_id, base_url, has_key)

    if not refresh:
        cached = _cache_get(cache_key)
        if cached is not None:
            return ProviderModelsResult(
                provider=provider_id,
                source="live",
                supports_refresh=supports_refresh,
                models=cached,
            )
        return ProviderModelsResult(
            provider=provider_id,
            source="curated",
            supports_refresh=supports_refresh,
            models=curated,
        )

    if not supports_refresh:
        return ProviderModelsResult(
            provider=provider_id,
            source="curated",
            supports_refresh=False,
            warning=None,
            models=curated,
        )
    if provider_id in ("openai", "gemini") and not has_key:
        return ProviderModelsResult(
            provider=provider_id,
            source="curated",
            supports_refresh=True,
            warning="key_missing",
            models=curated,
        )
    if not base_url:
        return ProviderModelsResult(
            provider=provider_id,
            source="curated",
            supports_refresh=True,
            warning="url_required",
            models=curated,
        )

    try:
        live = fetch_live_models(provider_id, resolved)
    except ProviderError as exc:
        return ProviderModelsResult(
            provider=provider_id,
            source="curated_fallback",
            supports_refresh=True,
            warning=exc.code,
            models=curated,
        )
    except Exception:
        return ProviderModelsResult(
            provider=provider_id,
            source="curated_fallback",
            supports_refresh=True,
            warning="unreachable",
            models=curated,
        )

    _cache_set(cache_key, live)
    return ProviderModelsResult(
        provider=provider_id,
        source="live",
        supports_refresh=True,
        models=live,
    )
