"""HTTP schemas of the rewrite API (plan 16e). Kept apart from api_schemas.py (deviation)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.rewrite.skills_audit import UnbackedSkill
from app.rewrite.types import LengthInfo, PagesInfo, PageSize, ReportItem, ScoreEstimate
from app.schemas import (
    Change,
    DraftItem,
    Gap,
    ImpliedSkill,
    SourceSpan,
    TrustReport,
    UserFact,
    UserLocation,
)


class RewriteOptionsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reorder_bullets: bool = True
    compose_summary: bool = True
    align_terms: bool = True  # accepted for contract compatibility; the engine has no such step
    condense: bool = False  # legacy alias of fit_length
    fit_length: bool = True  # word range + two-page fit; every drop is reviewable
    drop_irrelevant: bool = False  # accepted; no-op (condense covers dropping)
    surface_implied: bool = True
    allow_likely: bool = False
    page_size: PageSize = "A4"
    polish_user_facts: bool = True


class RewriteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    options: RewriteOptionsIn = Field(default_factory=RewriteOptionsIn)
    use_llm: bool = False
    copy_facts_from: str | None = None  # another draft of the same resume (plan 16c2)


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change_id: str
    decision: Literal["accepted", "rejected"]


class RewritePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decisions: list[DecisionIn] = Field(default_factory=list)
    accept_all: bool = False
    reject_all: bool = False


class EmptyBody(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SpanOut(BaseModel):
    id: str
    start: int
    end: int
    kind: str


class SourceOut(BaseModel):
    text: str
    spans: list[SpanOut]


class GapOut(Gap):
    fact_eligible: bool = False  # == len(allowed_targets) > 0
    allowed_targets: list[Literal["skills", "bullet"]] = Field(default_factory=list)
    required: bool = False  # the JD lists the skill in a required section


class EntryOption(BaseModel):
    id: str
    label: str


class UserFactOut(BaseModel):
    """What the client sees of a UserFact; never the entry fingerprints (plan 18d)."""

    id: str
    canonical: str
    display: str
    target: Literal["skills", "bullet"]
    entry_ids: list[str]
    statement: str | None
    attested: bool
    has_number: bool
    needs_entry: bool
    created_at: str

    @classmethod
    def of(cls, f: UserFact) -> "UserFactOut":
        return cls(
            id=f.id, canonical=f.canonical, display=f.display or f.canonical, target=f.target,
            entry_ids=list(f.entry_ids), statement=f.statement, attested=f.attested,
            has_number=f.has_number, needs_entry=f.needs_entry, created_at=f.created_at,
        )  # fmt: skip


class FactsLimit(BaseModel):
    current: int
    default: int
    hard_max: int


class FactsLimitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_facts: int


class FactSuggestionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canonical: str = Field(min_length=1, max_length=80)
    entry_id: str = Field(min_length=1, max_length=128)
    context: str = Field(min_length=1, max_length=500)
    context_mode: Literal["note_only", "selected_experience"] = "note_only"
    draft_revision: str | None = Field(default=None, max_length=128)
    preview_token: str | None = Field(default=None, max_length=128)
    consent_to_share: bool = False


class FactContextPreviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canonical: str = Field(min_length=1, max_length=80)
    entry_id: str = Field(min_length=1, max_length=128)
    context: str = Field(min_length=1, max_length=500)
    context_mode: Literal["note_only", "selected_experience"]


class FactContextPreviewOut(BaseModel):
    entry_id: str
    draft_revision: str
    provider: str
    context_mode: Literal["note_only", "selected_experience"]
    note: str
    selected_bullets: list[str] = Field(default_factory=list)
    preview_text: str
    requires_consent: bool = False
    consent_valid: bool = True
    preview_token: str


class FactSuggestionOut(BaseModel):
    statement: str
    source: Literal["ai", "template"] = "ai"
    verified: bool = False
    draft_revision: str | None = None
    verification_code: str | None = None


class FactNoteSuggestionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canonical: str = Field(min_length=1, max_length=80)
    entry_id: str = Field(min_length=1, max_length=128)
    draft_note: str | None = Field(default=None, max_length=500)
    failure_reason: str | None = Field(default=None, max_length=64)


class NoteSuggestionItem(BaseModel):
    note: str
    has_placeholders: bool = False
    focus: str = "action_and_audience"


class FactNoteSuggestionOut(BaseModel):
    suggestions: list[NoteSuggestionItem]
    source: Literal["ai", "template"] = "ai"
    guidance: str | None = None


class RewriteOut(BaseModel):
    id: str
    scan_id: str
    status: Literal["draft", "applied"]
    engine: str
    created_at: datetime
    updated_at: datetime
    source: SourceOut
    items: list[DraftItem]
    changes: list[Change]
    dropped: list[str]
    gaps: list[GapOut]
    implied: list[ImpliedSkill]
    user_facts: list[UserFactOut] = Field(default_factory=list)
    entry_options: list[EntryOption] = Field(default_factory=list)
    facts_limit: FactsLimit = Field(
        default_factory=lambda: FactsLimit(current=10, default=10, hard_max=50)
    )
    user_location: UserLocation | None = None
    location_needed: bool = False  # no address in the resume and none confirmed yet
    location_options: list[str] = Field(default_factory=list)  # countries for the <select>
    implications_version: str
    estimate: ScoreEstimate
    length: LengthInfo | None = None
    pages: PagesInfo | None = None
    report_items: list[ReportItem] = Field(default_factory=list)
    unbacked_skills: list[UnbackedSkill] = Field(default_factory=list)
    preview_text: str
    trust: TrustReport
    warnings: list[str] = Field(default_factory=list)
    llm_rejected_edits: int = 0
    applied_scan_id: str | None = None
    applied_resume_id: str | None = None


class RewriteSummary(BaseModel):
    id: str
    scan_id: str
    status: str
    engine: str
    created_at: datetime
    updated_at: datetime
    before: int
    after_accepted: int
    after_all: int
    pending: int
    applied_scan_id: str | None = None


class RewriteList(BaseModel):
    items: list[RewriteSummary]


class LlmEligibility(BaseModel):
    available: bool
    provider: str
    is_remote: bool
    resume_consent: bool
    needs_resume_consent: bool = False
    local_provider: str | None = None
    reason: str | None = None


class EligibilityOut(BaseModel):
    eligible: bool
    trust: TrustReport
    llm: LlmEligibility


class ApplyOut(BaseModel):
    scan_id: str
    resume_id: str
    match_rate: int


def span_out(sp: SourceSpan) -> SpanOut:
    return SpanOut(id=sp.id, start=sp.start, end=sp.end, kind=sp.kind)


class FactsOut(BaseModel):
    items: list[UserFactOut]
