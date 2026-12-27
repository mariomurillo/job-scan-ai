"""Public option/result types of the deterministic rewrite engine (plan 16c)."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.rewrite.config import DEFAULT_PAGE_SIZE
from app.schemas import ResumeDraft
from app.schemas.match import ScoreComponent

PageSize = Literal["A4", "LETTER"]
MessageCode = Literal["improved", "small_gain", "no_gain", "already_high"]
# Refusal codes: the engine returns them, it never raises.
REFUSAL_TRUST = "rewrite_trust_gate"
REFUSAL_LANGUAGE = "rewrite_language_gate"
REFUSAL_VERIFICATION = "rewrite_failed_verification"


class RewriteOptions(BaseModel):
    reorder_bullets: bool = True
    compose_summary: bool = True
    surface_implied: bool = True
    allow_likely: bool = False  # `likely` implications: explicit opt-in only
    condense: bool = False  # legacy alias: True means fit_length=True
    fit_length: bool = True  # plan 17b/17c2: word range + page fit, every drop reviewable
    max_pages_hint: int = 2
    page_size: PageSize = DEFAULT_PAGE_SIZE  # type: ignore[assignment]
    polish_user_facts: bool = True

    @model_validator(mode="after")
    def _condense_alias(self) -> "RewriteOptions":
        if self.condense:
            self.fit_length = True
        return self


LengthStatus = Literal["ok", "fixed", "partly_fixed", "too_long_unfixable", "too_short_info"]
PagesStatus = Literal["in_range", "fixed", "partly_fixed", "too_long_unfixable"]


class LengthInfo(BaseModel):
    words_before: int
    words_after_all: int
    words_after_accepted: int
    words_min: int = 400
    words_max: int = 1000
    status: LengthStatus
    drop_change_ids: list[str] = Field(default_factory=list)


class PagesInfo(BaseModel):
    source_pages: int | None = None
    estimated_before: int
    estimated_after_all: int
    estimated_after_accepted: int
    target: int = 2
    density: Literal["normal", "compact"] = "normal"
    status: PagesStatus
    is_estimate: bool = True
    drop_change_ids: list[str] = Field(default_factory=list)
    density_change_id: str | None = None


class ScoreEstimate(BaseModel):
    before: int
    after_all: int  # every proposed change applied
    after_accepted: int  # only accepted (format) changes applied
    after_resume_only: int = 0  # accepted changes without the user's own facts (16c2)
    components_before: list[ScoreComponent] = Field(default_factory=list)
    components_after: list[ScoreComponent] = Field(default_factory=list)
    gained: list[str] = Field(default_factory=list)
    gained_implied: list[str] = Field(default_factory=list)
    still_missing: list[str] = Field(default_factory=list)
    message_code: MessageCode
    message: str = ""
    disclaimer: str = ""


class RewriteResult(BaseModel):
    ok: bool
    refusal: str | None = None  # a REFUSAL_* code when ok is False
    refusal_detail: list[str] = Field(default_factory=list)  # trust/language issue codes
    draft: ResumeDraft | None = None
    scores: ScoreEstimate | None = None
    options: RewriteOptions = Field(default_factory=RewriteOptions)
    length: LengthInfo | None = None
    pages: PagesInfo | None = None


ReportItemStatus = Literal["fixed", "proposed", "needs_input", "cannot_fix", "not_applicable"]
ReportItemAction = Literal["location_form", "facts_form", "review_changes"]


class ReportItem(BaseModel):
    """What the generator did about one warn/fail check of the scan report (plan 17d)."""

    check_id: str
    title: str
    check_status: Literal["warn", "fail"]
    report_message: str
    recommendation: str | None = None
    status: ReportItemStatus
    message: str
    change_ids: list[str] = Field(default_factory=list)
    action: ReportItemAction | None = None
