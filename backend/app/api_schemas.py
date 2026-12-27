from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas import AppStatus, ParsedDocument, ScoreBand, SourceType


class ResumeOut(BaseModel):
    id: str
    created_at: datetime
    name: str
    source_type: SourceType
    word_count: int
    page_count: int | None = None
    warnings: list[str] = Field(default_factory=list)


class ResumeDetail(ResumeOut):
    parsed: ParsedDocument


class ResumeList(BaseModel):
    items: list[ResumeOut]


class ScanCreate(BaseModel):
    resume_id: str
    job_text: str
    job_title: str | None = None
    company: str | None = None
    parent_scan_id: str | None = None


class ScanPatch(BaseModel):
    status: AppStatus | None = None
    excluded_skills: list[str] | None = None
    notes: str | None = None
    job_title: str | None = None
    company: str | None = None


class ScanSummary(BaseModel):
    id: str
    created_at: datetime
    job_title: str | None = None
    company: str | None = None
    match_rate: int
    band: ScoreBand
    status: AppStatus
    resume_id: str
    resume_name: str
    parent_scan_id: str | None = None


class ScanList(BaseModel):
    items: list[ScanSummary]
    total: int


class LimitsOut(BaseModel):
    max_upload_bytes: int
    max_text_chars: int
    min_job_text_chars: int


class MetaOut(BaseModel):
    engine_version: str
    taxonomy_version: str
    limits: LimitsOut
    llm: "LlmMetaOut | None" = None


class HealthOut(BaseModel):
    status: str
    engine_version: str


class ProviderInfoOut(BaseModel):
    id: str
    label: str
    locality: str
    needs_key: str
    key_env: str | None = None
    default_model: str | None = None
    default_base_url: str | None = None
    base_url_editable: bool = False
    extra_fields: list[str] = Field(default_factory=list)
    privacy_note: str = ""
    key_help_url: str | None = None


class ProviderList(BaseModel):
    items: list[ProviderInfoOut]


class ModelOptionOut(BaseModel):
    id: str
    label: str
    tier: Literal["fast", "balanced", "quality"] = "balanced"
    recommended: bool = False
    supports_json_schema: bool = True
    is_reasoning: bool = False
    context_length: int | None = None


class ProviderModelsOut(BaseModel):
    provider: str
    source: Literal["curated", "live", "curated_fallback"]
    supports_refresh: bool
    warning: str | None = None
    models: list[ModelOptionOut] = Field(default_factory=list)


class ProviderStateOut(BaseModel):
    id: str
    model: str
    base_url: str
    extra: dict[str, str] = Field(default_factory=dict)
    is_remote: bool
    consent: bool
    resume_consent: bool = False
    needs_key: str
    key_env: str | None = None
    key_configured: bool
    key_hint: str | None = None
    locked_fields: list[str] = Field(default_factory=list)
    usable: bool
    reason: str | None = None


class LlmSettingsOut(BaseModel):
    provider: str
    bound_local: bool
    providers: list[ProviderStateOut]


class LlmSettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str | None = None
    target: str | None = None
    model: str | None = Field(default=None, max_length=100)
    base_url: str | None = Field(default=None, max_length=300)
    extra: dict[str, str] | None = None
    consent: bool | None = None
    resume_consent: bool | None = None


class LlmTestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str


class LlmTestOut(BaseModel):
    ok: bool
    latency_ms: int | None = None
    model: str | None = None
    code: str | None = None
    message: str | None = None


class LlmMetaOut(BaseModel):
    provider: str
    label: str
    is_remote: bool
    usable: bool


MetaOut.model_rebuild()

__all__ = [
    "LlmMetaOut",
    "LlmSettingsIn",
    "LlmSettingsOut",
    "LlmTestIn",
    "LlmTestOut",
    "ModelOptionOut",
    "ProviderInfoOut",
    "ProviderList",
    "ProviderModelsOut",
    "ProviderStateOut",
    "HealthOut",
    "LimitsOut",
    "MetaOut",
    "ResumeDetail",
    "ResumeList",
    "ResumeOut",
    "ScanCreate",
    "ScanList",
    "ScanPatch",
    "ScanSummary",
]
