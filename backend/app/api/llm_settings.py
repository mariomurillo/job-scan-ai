"""Non-secret LLM settings API. No endpoint accepts or returns an API key (plan 13c)."""

import json
import logging
import time
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api_schemas import (
    LlmSettingsIn,
    LlmSettingsOut,
    LlmTestIn,
    LlmTestOut,
    ModelOptionOut,
    ProviderInfoOut,
    ProviderList,
    ProviderModelsOut,
    ProviderStateOut,
)
from app.config import Settings
from app.errors import AppError
from app.llm import get_extractor
from app.llm._common import BaseAdapter, check_model
from app.llm.errors import ProviderError
from app.llm.keys import KeyStore
from app.llm.model_catalog import get_provider_models
from app.llm.netguard import guard_url
from app.llm.prompt import MAX_TOKENS_TEST
from app.llm.registry import PROVIDERS, ProviderInfo
from app.llm.settings_store import (
    ResolvedLlm,
    get_provider_row,
    resolve,
    save_provider_settings,
    set_active_provider,
    set_consent,
    set_resume_consent,
)
from app.security import (
    RateLimiter,
    bound_local,
    require_local_client,
    require_local_origin,
)

router = APIRouter(
    prefix="/settings/llm", tags=["llm-settings"], dependencies=[Depends(require_local_origin)]
)

TEST_JD = (
    "We are hiring a data engineer. Requirements: Python, SQL, dbt, Airflow and "
    "strong communication skills."
)
_LIMITER_ATTR = "llm_test_limiter"
_MODELS_LIMITER_ATTR = "llm_models_limiter"


def _db(request: Request) -> Any:
    with request.app.state.session_factory() as db:
        yield db


DbDep = Annotated[Session, Depends(_db)]


def _info(provider: str) -> ProviderInfo:
    info = PROVIDERS.get(provider.lower())
    if info is None:
        raise AppError("not_found", "Unknown provider.", 404, "provider")
    return info


def _locked(settings: Settings, active: str, pid: str) -> list[str]:
    out: list[str] = []
    if settings.llm_provider:
        out.append("provider")
    if pid == active and settings.llm_model:
        out.append("model")
    if pid == active and settings.llm_url and PROVIDERS[pid].base_url_editable:
        out.append("base_url")
    if (
        pid == active
        and settings.llm_provider
        and (settings.llm_remote_consent or settings.llm_allow_remote)
    ):
        out.append("consent")
    if pid == active and settings.llm_provider and settings.llm_resume_consent:
        out.append("resume_consent")
    return out


def _state(db: Session, request: Request, pid: str, active: str) -> ProviderStateOut:
    settings: Settings = request.app.state.settings
    keys: KeyStore = request.app.state.llm_keys
    info = PROVIDERS[pid]
    r = resolve(db, settings, keys, pid)
    return ProviderStateOut(
        id=pid,
        model=r.model,
        base_url=r.base_url,
        extra=r.extra,
        is_remote=r.is_remote,
        consent=r.consent,
        resume_consent=r.resume_consent,
        needs_key=info.needs_key,
        key_env=info.key_env,
        key_configured=keys.configured(pid),
        key_hint=keys.hint(pid),
        locked_fields=_locked(settings, active, pid),
        usable=r.usable,
        reason=r.reason,
    )


def _out(db: Session, request: Request) -> LlmSettingsOut:
    active = resolve(db, request.app.state.settings, request.app.state.llm_keys).provider
    return LlmSettingsOut(
        provider=active,
        bound_local=bound_local(request),
        providers=[_state(db, request, pid, active) for pid in PROVIDERS],
    )


@router.get("/providers", response_model=ProviderList)
def list_providers() -> ProviderList:
    return ProviderList(
        items=[
            ProviderInfoOut(**p.model_dump(exclude={"adapter", "json_mode"}))
            for p in PROVIDERS.values()
        ]
    )


logger = logging.getLogger("resumatch.llm.settings")


def _models_limiter(request: Request) -> RateLimiter:
    st = request.app.state
    if not hasattr(st, _MODELS_LIMITER_ATTR):
        setattr(st, _MODELS_LIMITER_ATTR, RateLimiter(10))
    limiter: RateLimiter = getattr(st, _MODELS_LIMITER_ATTR)
    return limiter


@router.get("/providers/{provider_id}/models", response_model=ProviderModelsOut)
def list_provider_models(
    provider_id: str,
    request: Request,
    db: DbDep,
    refresh: bool = Query(default=False),
) -> ProviderModelsOut:
    info = _info(provider_id)
    if refresh:
        require_local_client(request)
        _models_limiter(request).check()
    resolved = resolve(db, request.app.state.settings, request.app.state.llm_keys, info.id)
    start = time.perf_counter()
    res = get_provider_models(info.id, resolved, refresh=refresh)
    logger.log(
        logging.WARNING if res.source == "curated_fallback" else logging.INFO,
        "event=model_catalog operation=llm stage=catalog outcome=%s duration_ms=%d",
        res.source,
        int((time.perf_counter() - start) * 1000),
    )
    return ProviderModelsOut(
        provider=res.provider,
        source=res.source,
        supports_refresh=res.supports_refresh,
        warning=res.warning,
        models=[ModelOptionOut(**m.model_dump()) for m in res.models],
    )


@router.get("", response_model=LlmSettingsOut)
def get_settings(request: Request, db: DbDep) -> LlmSettingsOut:
    return _out(db, request)


def _snapshot(db: Session, pid: str) -> dict[str, Any] | None:
    row = get_provider_row(db, pid)
    if row is None:
        return None
    return {
        k: getattr(row, k)
        for k in (
            "model",
            "base_url",
            "extra_json",
            "consent_at",
            "consent_target",
            "resume_consent_at",
            "resume_consent_target",
        )
    }


def _restore(db: Session, pid: str, snap: dict[str, Any] | None) -> None:
    row = get_provider_row(db, pid)
    if row is None:
        return
    if snap is None:
        db.delete(row)
    else:
        for k, v in snap.items():
            setattr(row, k, v)
    db.commit()


def _validate_fields(
    body: LlmSettingsIn, info: ProviderInfo, settings: Settings, active: str
) -> None:
    locked = _locked(settings, active, info.id)
    if body.model is not None:
        if "model" in locked:
            raise AppError("locked_by_env", "Model is set by the environment.", 409, "model")
        if body.model:
            try:
                check_model(body.model)
            except ValueError as exc:
                raise AppError("validation_error", "Invalid model name.", 422, "model") from exc
    if body.base_url is not None:
        if "base_url" in locked:
            raise AppError("locked_by_env", "URL is set by the environment.", 409, "base_url")
        if body.base_url:
            try:
                if not info.base_url_editable:
                    raise ProviderError("blocked_url")
                guard_url(body.base_url, info.id, resolve_dns=False)
            except ProviderError as exc:
                raise AppError("blocked_url", exc.message, 422, "base_url") from exc
    if body.extra is not None and not set(body.extra) <= set(info.extra_fields):
        raise AppError("validation_error", "Unknown extra field.", 422, "extra")
    if body.consent is False and "consent" in locked:
        raise AppError("locked_by_env", "Consent is set by the environment.", 409, "consent")
    if body.resume_consent is False and "resume_consent" in locked:
        raise AppError(
            "locked_by_env", "Resume consent is set by the environment.", 409, "resume_consent"
        )


def _check_activation(r: ResolvedLlm, info: ProviderInfo) -> None:
    if info.adapter == "none":
        return
    if r.reason == "key_missing":
        raise AppError(
            "key_missing", f"Set {info.key_env} in the environment and restart.", 409, "provider"
        )
    if r.reason == "consent_required":
        raise AppError("consent_required", "Consent is required for this provider.", 409, "consent")
    if r.reason == "blocked_url":
        raise AppError("blocked_url", "That address is not allowed.", 422, "base_url")
    if r.reason is not None:
        raise AppError("validation_error", f"Missing setting: {r.reason}.", 422, "provider")


@router.put("", response_model=LlmSettingsOut, dependencies=[Depends(require_local_client)])
def put_settings(body: LlmSettingsIn, request: Request, db: DbDep) -> LlmSettingsOut:
    settings: Settings = request.app.state.settings
    keys: KeyStore = request.app.state.llm_keys
    active = resolve(db, settings, keys).provider
    target = _info(body.target or body.provider or active)
    activate = _info(body.provider) if body.provider else None
    if activate is not None and settings.llm_provider and activate.id != active:
        raise AppError("locked_by_env", "Provider is set by the environment.", 409, "provider")
    touches = any(
        v is not None
        for v in (body.model, body.base_url, body.extra, body.consent, body.resume_consent)
    )
    _validate_fields(body, target, settings, active)
    snap = _snapshot(db, target.id)
    if touches:
        row = get_provider_row(db, target.id)
        save_provider_settings(
            db,
            target.id,
            model=body.model if body.model is not None else (row.model if row else None),
            base_url=body.base_url
            if body.base_url is not None
            else (row.base_url if row else None),
            extra=body.extra
            if body.extra is not None
            else (json.loads(row.extra_json) if row and row.extra_json else None),
        )
        if body.consent is not None:
            r = resolve(db, settings, keys, target.id)
            set_consent(db, target.id, r.base_url, body.consent and r.is_remote)
            if body.consent is False and target.id == active and not settings.llm_provider:
                set_active_provider(db, "none")
        if body.resume_consent is not None:
            r = resolve(db, settings, keys, target.id)
            if body.resume_consent is True and r.is_remote and not r.consent:
                _restore(db, target.id, snap)
                raise AppError(
                    "consent_required", "Consent is required for this provider.", 409, "consent"
                )
            set_resume_consent(db, target.id, r.base_url, body.resume_consent and r.is_remote)
    if activate is not None:
        r = resolve(db, settings, keys, activate.id)
        try:
            _check_activation(r, activate)
        except AppError:
            _restore(db, target.id, snap)
            raise
        if not settings.llm_provider:
            set_active_provider(db, activate.id)
    return _out(db, request)


def _limiter(request: Request) -> RateLimiter:
    st = request.app.state
    if not hasattr(st, _LIMITER_ATTR):
        setattr(st, _LIMITER_ATTR, RateLimiter(5))
    limiter: RateLimiter = getattr(st, _LIMITER_ATTR)
    return limiter


@router.post("/test", response_model=LlmTestOut, dependencies=[Depends(require_local_client)])
def test_provider(body: LlmTestIn, request: Request, db: DbDep) -> LlmTestOut:
    info = _info(body.provider)
    _limiter(request).check()
    r = resolve(db, request.app.state.settings, request.app.state.llm_keys, info.id)
    if info.adapter == "none":
        return LlmTestOut(ok=False, code="not_configured", message="Nothing to test.")
    if not r.usable:
        code = {"key_missing": "not_configured", "blocked_url": "blocked_url"}.get(
            r.reason or "", r.reason or "not_configured"
        )
        return LlmTestOut(ok=False, code=code, message=f"Not ready: {r.reason}.")
    extractor = get_extractor(r)
    if extractor.name == "none":
        return LlmTestOut(ok=False, code="not_configured", message="Invalid configuration.")
    start = time.perf_counter()
    try:
        if isinstance(extractor, BaseAdapter):
            extractor.extract(TEST_JD, max_tokens=MAX_TOKENS_TEST, task="settings_test")
        else:
            extractor.extract(TEST_JD)
    except ProviderError as exc:
        logger.warning(
            "event=provider_test operation=llm stage=test outcome=failed "
            "error_code=%s duration_ms=%d",
            exc.code,
            int((time.perf_counter() - start) * 1000),
        )
        return LlmTestOut(ok=False, code=exc.code, message=exc.message)
    except Exception:  # noqa: BLE001 - never leak details
        logger.warning(
            "event=provider_test operation=llm stage=test outcome=failed "
            "error_code=unexpected duration_ms=%d",
            int((time.perf_counter() - start) * 1000),
        )
        return LlmTestOut(ok=False, code="invalid_response", message="Unexpected failure.")
    ms = int((time.perf_counter() - start) * 1000)
    logger.info("event=provider_test operation=llm stage=test outcome=success duration_ms=%d", ms)
    return LlmTestOut(ok=True, latency_ms=ms, model=r.model)
