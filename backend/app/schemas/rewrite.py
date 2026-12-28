"""Resume structure model with source spans (plan 16b)."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SpanId = str

SpanKind = Literal[
    "name",
    "headline",
    "contact",
    "summary_sentence",
    "entry_title",
    "entry_company",
    "entry_dates",
    "entry_location",
    "entry_tech_stack",
    "bullet",
    "skill_group_label",
    "skill_item",
    "education_line",
    "cert_line",
    "project_line",
    "other_line",
    "heading",
]


class SourceSpan(BaseModel):
    id: SpanId
    start: int
    end: int  # [start, end) over ParsedDocument.text
    kind: SpanKind
    section_index: int
    entry_id: str | None = None
    text: str


class ExperienceEntry(BaseModel):
    id: str
    title: SpanId | None = None
    company: SpanId | None = None
    dates: SpanId | None = None
    location: SpanId | None = None
    bullets: list[SpanId] = Field(default_factory=list)
    tech_stack: list[SpanId] = Field(default_factory=list)
    # Header text that could not be split into title/company (never guessed).
    other: list[SpanId] = Field(default_factory=list)
    # Job found under a non-standard heading (plan 19b); ids are p1, p2, ...
    promoted: bool = False


class SourceFacts(BaseModel):
    """Normalized facts extracted from the whole resume text (sorted, deterministic)."""

    numbers: list[str] = Field(default_factory=list)
    dates: list[str] = Field(default_factory=list)
    skills: dict[str, list[SpanId]] = Field(default_factory=dict)
    proper_nouns: list[str] = Field(default_factory=list)
    degrees: list[str] = Field(default_factory=list)
    tokens: list[str] = Field(default_factory=list)


class ResumeModel(BaseModel):
    source_sha256: str
    spans: dict[SpanId, SourceSpan] = Field(default_factory=dict)
    header: list[SpanId] = Field(default_factory=list)
    summary: list[SpanId] = Field(default_factory=list)
    experience: list[ExperienceEntry] = Field(default_factory=list)
    skills: list[SpanId] = Field(default_factory=list)
    education: list[SpanId] = Field(default_factory=list)
    certifications: list[SpanId] = Field(default_factory=list)
    projects: list[SpanId] = Field(default_factory=list)
    other: list[tuple[str, list[SpanId]]] = Field(default_factory=list)
    unassigned: list[SpanId] = Field(default_factory=list)
    facts: SourceFacts = Field(default_factory=SourceFacts)
    coverage: float = 0.0
    # Plan 19b: old stored models load with the defaults (model_version 1).
    model_version: int = 1
    section_overrides: dict[SpanId, str] = Field(default_factory=dict)
    promotion_skipped: list[str] = Field(default_factory=list)


class TrustIssue(BaseModel):
    code: str
    message: str


class TrustReport(BaseModel):
    ok: bool
    blockers: list[TrustIssue] = Field(default_factory=list)
    warnings: list[TrustIssue] = Field(default_factory=list)
    coverage: float = 0.0


class LanguageVerdict(BaseModel):
    ok: bool
    en_ratio: float
    other_ratio: float
    non_latin_ratio: float


ImplicationTier = Literal["strong", "likely"]


class Implication(BaseModel):
    """One curated relation of implications.json (plan 16b3)."""

    source: str
    target: str
    kind: Literal["implies", "related"]
    tier: ImplicationTier | None = None
    why: str


class ImplicationHop(BaseModel):
    source: str
    target: str
    tier: ImplicationTier
    why: str


class AppliedImplication(BaseModel):
    id: str
    target: str  # canonical B asked by the job
    chain: list[ImplicationHop]  # 1 or 2 hops
    anchor: str  # canonical A with direct (exact) evidence
    anchor_spans: list[SpanId]
    form: Literal["skills_item", "inline_paren", "summary_paren"]
    data_version: str


class Evidence(BaseModel):
    kind: Literal["direct", "implied", "none"]
    spans: list[SpanId] = Field(default_factory=list)
    chain: list[ImplicationHop] = Field(default_factory=list)
    anchor: str | None = None


# ---- Draft model (plan 16b2) ----

Op = Literal[
    "keep",
    "reorder",
    "surface",
    "rephrase",
    "imply",
    "compose_summary",
    "condense",
    "drop",
    "normalize_heading",
    "normalize_format",
    "user_fact",
    "user_contact",
]
OPS: tuple[str, ...] = (
    "keep",
    "reorder",
    "surface",
    "rephrase",
    "imply",
    "compose_summary",
    "condense",
    "drop",
    "normalize_heading",
    "normalize_format",
    "user_fact",
    "user_contact",
)
Decision = Literal["pending", "accepted", "rejected"]
ItemRole = Literal[
    "name",
    "headline",
    "contact",
    "summary",
    "entry_title",
    "entry_company",
    "entry_dates",
    "entry_location",
    "entry_tech_stack",
    "bullet",
    "skill_group_label",
    "skill",
    "education",
    "cert",
    "project",
    "other",
    "heading",
]


class DraftItem(BaseModel):
    id: str
    section: str  # destination section kind
    entry_id: str | None = None
    role: ItemRole
    text: str
    sources: list[SpanId] = Field(default_factory=list)
    op: Op
    origin: Literal["engine", "llm", "user"] = "engine"
    user_fact_id: str | None = None
    implication: AppliedImplication | None = None
    decision: Decision = "pending"
    reason: str = ""


class Change(BaseModel):
    id: str
    op: Op
    item_ids: list[str] = Field(default_factory=list)
    before: str | None = None
    after: str | None = None
    sources: list[SpanId] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    reason: str = ""
    decision: Decision = "pending"
    implication: AppliedImplication | None = None


class Gap(BaseModel):
    canonical: str
    display: str
    category: str
    importance: float
    suggestion: str
    related_to: list[str] = Field(default_factory=list)


class ImpliedSkill(BaseModel):
    canonical: str
    display: str
    importance: float
    evidence: Evidence
    change_id: str | None = None
    status: Literal["proposed", "accepted", "rejected"] = "proposed"


class Violation(BaseModel):
    item_id: str | None = None
    code: str
    token: str | None = None
    message: str = ""


class ResumeDraft(BaseModel):
    model_sha256: str
    items: list[DraftItem] = Field(default_factory=list)
    changes: list[Change] = Field(default_factory=list)
    dropped: list[SpanId] = Field(default_factory=list)
    gaps: list[Gap] = Field(default_factory=list)
    implied: list[ImpliedSkill] = Field(default_factory=list)
    violations: list[Violation] = Field(default_factory=list)
    implications_version: str = ""
    failed: bool = False  # True when the whole draft was discarded (rewrite_failed_verification)


class UserFactIn(BaseModel):
    """A fact the user confirms and the resume does not state (plan 16c2). Structured only."""

    model_config = ConfigDict(extra="forbid")

    canonical: str
    target: Literal["skills", "bullet"]
    entry_ids: list[str] = Field(default_factory=list)
    statement: str | None = None
    attested: bool
    expected_revision: str | None = None  # optimistic guard for a previously verified preview


class UserFact(UserFactIn):
    id: str
    created_at: str
    has_number: bool = False
    display: str = ""  # display only; the verifier never trusts it (18c)
    entry_fps: list[str] = Field(default_factory=list)  # parallel to entry_ids
    needs_entry: bool = False  # legacy `skills` fact without an experience

    @model_validator(mode="before")
    @classmethod
    def _load_legacy(cls, data: Any) -> Any:
        """Load 16c2 JSON (single `entry_id`, no fingerprint); flag skills without entry."""
        if not isinstance(data, dict):
            return data
        if "entry_id" not in data and "entry_ids" in data:
            return data
        d = {k: v for k, v in data.items() if k != "entry_id"}
        if "entry_ids" not in d:
            old = data.get("entry_id")
            d["entry_ids"] = [old] if old else []
        if d.get("target") == "skills" and not d["entry_ids"]:
            d["needs_entry"] = True
        return d


class UserLocationIn(BaseModel):
    """City + state/country the user confirms (plan 17a). Structured only, never free text."""

    model_config = ConfigDict(extra="forbid")

    city: str
    region: str
    attested: bool


class UserLocation(UserLocationIn):
    created_at: str
