"""Non-secret LLM settings in SQLite and per-scan resolution (env > DB > registry)."""

import json
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, SecretStr
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import LlmProviderSetting, LlmSetting
from app.llm.errors import ProviderError
from app.llm.keys import KeyStore
from app.llm.netguard import guard_url, is_local_host
from app.llm.registry import ProviderInfo, get_provider

Source = Literal["env", "db", "default"]
Reason = Literal["key_missing", "consent_required", "blocked_url", "model_required", "url_required"]


class ResolvedLlm(BaseModel):
    provider: str
    model: str
    base_url: str
    extra: dict[str, str]
    api_key: SecretStr | None
    is_remote: bool
    consent: bool
    resume_consent: bool = False  # plan 16d: the resume text may be sent (True for local)
    source: dict[str, Source]  # provider, model, base_url
    usable: bool
    reason: Reason | None


def now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def host_of(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def _is_remote(info: ProviderInfo, base_url: str) -> bool:
    if info.locality == "by_host":
        return not is_local_host(host_of(base_url))
    return info.locality == "remote"


# --- DB access ---------------------------------------------------------------------


def get_active_provider(db: Session) -> str | None:
    row = db.get(LlmSetting, 1)
    return row.provider if row else None


def set_active_provider(db: Session, provider: str) -> None:
    row = db.get(LlmSetting, 1)
    if row is None:
        db.add(LlmSetting(id=1, provider=provider, updated_at=now_iso()))
    else:
        row.provider = provider
        row.updated_at = now_iso()
    db.commit()


def get_provider_row(db: Session, provider: str) -> LlmProviderSetting | None:
    return db.get(LlmProviderSetting, provider)


def save_provider_settings(
    db: Session,
    provider: str,
    *,
    model: str | None,
    base_url: str | None,
    extra: dict[str, str] | None = None,
) -> LlmProviderSetting:
    """Upsert non-secret fields. Consent is revoked when the base_url host changes."""
    row = db.get(LlmProviderSetting, provider)
    if row is None:
        row = LlmProviderSetting(provider=provider, updated_at=now_iso())
        db.add(row)
    if row.consent_target and host_of(base_url or "") != row.consent_target:
        row.consent_at = None
        row.consent_target = None
    if row.resume_consent_target and host_of(base_url or "") != row.resume_consent_target:
        row.resume_consent_at = None
        row.resume_consent_target = None
    row.model = model or None
    row.base_url = base_url or None
    row.extra_json = json.dumps(extra, sort_keys=True) if extra else None
    row.updated_at = now_iso()
    db.commit()
    return row


def set_consent(db: Session, provider: str, base_url: str, granted: bool) -> None:
    row = db.get(LlmProviderSetting, provider)
    if row is None:
        row = LlmProviderSetting(provider=provider, updated_at=now_iso())
        db.add(row)
    row.consent_at = now_iso() if granted else None
    row.consent_target = host_of(base_url) if granted else None
    if not granted:  # revoking the JD consent revokes the resume consent too
        row.resume_consent_at = None
        row.resume_consent_target = None
    row.updated_at = now_iso()
    db.commit()


def set_resume_consent(db: Session, provider: str, base_url: str, granted: bool) -> None:
    """Separate consent to send the RESUME content (plan 16d); per provider and host."""
    row = db.get(LlmProviderSetting, provider)
    if row is None:
        row = LlmProviderSetting(provider=provider, updated_at=now_iso())
        db.add(row)
    row.resume_consent_at = now_iso() if granted else None
    row.resume_consent_target = host_of(base_url) if granted else None
    row.updated_at = now_iso()
    db.commit()


# --- Resolution --------------------------------------------------------------------


def _blocked(url: str, provider: str) -> bool:
    try:
        guard_url(url, provider, resolve_dns=False)  # DNS is checked per call in http.post_json
    except ProviderError as exc:
        return exc.code == "blocked_url"
    return False


def _extra(row: LlmProviderSetting | None, info: ProviderInfo) -> dict[str, str]:
    if row is None or not row.extra_json:
        return {}
    try:
        data = json.loads(row.extra_json)
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if k in info.extra_fields and isinstance(v, str) and v}


def resolve(
    db: Session, settings: Settings, keys: KeyStore, provider_id: str | None = None
) -> ResolvedLlm:
    """Resolve the active LLM configuration (or `provider_id`'s). Never cached."""
    source: dict[str, Source] = {}
    if settings.llm_provider:
        provider, source["provider"] = settings.llm_provider.lower(), "env"
    elif (stored := get_active_provider(db)) is not None:
        provider, source["provider"] = stored.lower(), "db"
    else:
        provider, source["provider"] = "none", "default"
    is_active = provider_id is None or provider_id.lower() == provider
    if provider_id is not None and not is_active:
        provider, source["provider"] = provider_id.lower(), "db"

    info = get_provider(provider)
    if info is None:
        return ResolvedLlm(
            provider=provider,
            model="",
            base_url="",
            extra={},
            api_key=None,
            is_remote=False,
            consent=False,
            source={**source, "model": "default", "base_url": "default"},
            usable=False,
            reason=None,
        )

    row = get_provider_row(db, provider)
    model, source["model"] = info.default_model or "", "default"
    if is_active and settings.llm_model:
        model, source["model"] = settings.llm_model, "env"
    elif row and row.model:
        model, source["model"] = row.model, "db"
    base_url, source["base_url"] = info.default_base_url or "", "default"
    if info.base_url_editable:
        if is_active and settings.llm_url:
            base_url, source["base_url"] = settings.llm_url, "env"
        elif row and row.base_url:
            base_url, source["base_url"] = row.base_url, "db"

    api_key = keys.get(provider)
    is_remote = _is_remote(info, base_url) if info.adapter != "none" else False
    db_consent = bool(row and row.consent_at and row.consent_target == host_of(base_url))
    db_resume_consent = bool(
        row and row.resume_consent_at and row.resume_consent_target == host_of(base_url)
    )
    if not is_remote:
        consent = True
        resume_consent = True
    else:
        env_consent = source["provider"] == "env" and (
            settings.llm_remote_consent or settings.llm_allow_remote
        )
        env_resume_consent = source["provider"] == "env" and settings.llm_resume_consent
        consent = env_consent or db_consent
        resume_consent = env_resume_consent or db_resume_consent

    reason: Reason | None = None
    if info.adapter == "none":
        pass
    elif info.needs_key == "required" and api_key is None:
        reason = "key_missing"
    elif not base_url:
        reason = "url_required"
    elif not model:
        reason = "model_required"
    elif _blocked(base_url, provider):
        reason = "blocked_url"
    elif is_remote and not consent:
        reason = "consent_required"

    return ResolvedLlm(
        provider=provider,
        model=model,
        base_url=base_url,
        extra=_extra(row, info),
        api_key=api_key,
        is_remote=is_remote,
        consent=consent,
        resume_consent=resume_consent,
        source=source,
        usable=info.adapter != "none" and reason is None,
        reason=reason,
    )
