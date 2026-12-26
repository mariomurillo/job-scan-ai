"""Row <-> object conversion and the outdated checks for stored rewrites (plan 16e)."""

import json
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.orm import Session

from app.db.models import Rewrite, Scan
from app.errors import AppError
from app.nlp.implications import get_implications
from app.nlp.taxonomy import load_taxonomy
from app.parsing import parse_resume
from app.rewrite import config
from app.rewrite.confirmable import allowed_targets, job_skill
from app.rewrite.entry_fp import entry_options
from app.rewrite.types import LengthInfo, PagesInfo, RewriteOptions, ScoreEstimate
from app.rewrite.user_facts import DEFAULT_MAX_FACTS, HARD_MAX_FACTS
from app.rewrite.user_location import country_options
from app.rewrite_api_schemas import (
    EntryOption,
    FactsLimit,
    GapOut,
    RewriteOut,
    SourceOut,
    UserFactOut,
    span_out,
)
from app.schemas import (
    Gap,
    JobAnalysis,
    ResumeDraft,
    ResumeModel,
    TrustReport,
    UserFact,
    UserLocation,
)
from app.scoring.weights import ENGINE_VERSION


@dataclass
class Loaded:
    row: Rewrite
    model: ResumeModel
    draft: ResumeDraft
    options: RewriteOptions
    estimate: ScoreEstimate
    trust: TrustReport
    warnings: list[str]
    source_text: str = ""
    facts: list[UserFact] = field(default_factory=list)
    llm_rejected: int = 0
    location: UserLocation | None = None
    length: LengthInfo | None = None
    pages: PagesInfo | None = None
    has_address: bool | None = None  # of the ORIGINAL resume; None for older drafts


def current_versions() -> tuple[str, str, str]:
    g = get_implications()
    return ENGINE_VERSION, load_taxonomy().version, g.version if g else ""


def get_row(db: Session, rid: str) -> Rewrite:
    row = db.get(Rewrite, rid)
    if row is None:
        raise AppError("not_found", "Rewrite not found.", 404)
    return row


def get_scan(db: Session, scan_id: str) -> Scan:
    scan = db.get(Scan, scan_id)
    if scan is None:
        raise AppError("not_found", "Scan not found.", 404)
    return scan


def _location(row: Rewrite) -> UserLocation | None:
    """Fail closed: an unreadable stored value counts as no location (the item is reverted)."""
    if not row.user_location_json:
        return None
    try:
        return UserLocation.model_validate_json(row.user_location_json)
    except ValueError:
        return None


def _load_facts(raw: str | None) -> list[UserFact]:
    """Tolerant read of the stored facts: a damaged row never breaks the draft (plan 18f)."""
    try:
        data = json.loads(raw or "[]")
    except ValueError:
        return []
    out: list[UserFact] = []
    for item in data[:HARD_MAX_FACTS] if isinstance(data, list) else []:
        try:
            out.append(UserFact.model_validate(item))
        except ValueError:
            continue
    return out


def load(row: Rewrite) -> Loaded:
    meta = json.loads(row.options_json)
    return Loaded(
        row=row,
        model=ResumeModel.model_validate_json(row.model_json),
        draft=ResumeDraft.model_validate_json(row.draft_json),
        options=RewriteOptions.model_validate(meta["options"]),
        estimate=ScoreEstimate.model_validate_json(row.estimate_json),
        trust=TrustReport.model_validate(meta["trust"]),
        warnings=list(meta.get("warnings", [])),
        source_text=meta.get("source_text", ""),
        llm_rejected=int(meta.get("llm_rejected_edits", 0)),
        facts=_load_facts(row.user_facts_json),
        location=_location(row),
        has_address=meta.get("has_address"),
        length=LengthInfo.model_validate(meta["length"]) if meta.get("length") else None,
        pages=PagesInfo.model_validate(meta["pages"]) if meta.get("pages") else None,
    )


def outdated_warnings(row: Rewrite, model: ResumeModel | None = None) -> list[str]:
    eng, tax, imp = current_versions()
    out: list[str] = []
    if row.implications_version != imp:
        out.append("implications_outdated")
    old_model = model is not None and model.model_version < config.MODEL_VERSION
    if row.engine_version != eng or row.taxonomy_version != tax or old_model:
        out.append("rewrite_outdated")
    return out


def location_needed(ld: Loaded) -> bool:
    if ld.location is not None:
        return False
    has = ld.has_address
    if has is None:  # drafts created before plan 17a2
        has = parse_resume(None, None, ld.source_text).contact.has_address
    return not has


def _gap_out(g: Gap, job: JobAnalysis, ld: Loaded, confirmed: set[str]) -> GapOut:
    targets = allowed_targets(g.canonical, job, ld.draft, ld.model, confirmed)
    sk = job_skill(job, g.canonical)
    return GapOut(
        **g.model_dump(), fact_eligible=bool(targets), allowed_targets=targets,
        required=bool(sk and sk.in_required_section),
    )  # fmt: skip


def to_out(ld: Loaded, preview: str, job: JobAnalysis) -> RewriteOut:
    row, d = ld.row, ld.draft
    confirmed = {f.canonical for f in ld.facts}
    return RewriteOut(
        id=row.id,
        scan_id=row.scan_id,
        status=row.status,
        engine=row.engine,
        created_at=datetime.fromisoformat(row.created_at),
        updated_at=datetime.fromisoformat(row.updated_at),
        source=SourceOut(text=ld.source_text, spans=[span_out(s) for s in ld.model.spans.values()]),
        items=d.items,
        changes=d.changes,
        dropped=d.dropped,
        gaps=[_gap_out(g, job, ld, confirmed) for g in d.gaps],
        implied=d.implied,
        user_facts=[UserFactOut.of(f) for f in ld.facts],
        entry_options=[EntryOption(id=i, label=lb) for i, lb in entry_options(ld.model)],
        facts_limit=FactsLimit(
            current=row.max_facts, default=DEFAULT_MAX_FACTS, hard_max=HARD_MAX_FACTS
        ),
        user_location=ld.location,
        location_needed=location_needed(ld),
        location_options=country_options(),
        implications_version=row.implications_version,
        estimate=ld.estimate,
        length=ld.length,
        pages=ld.pages,
        preview_text=preview,
        trust=ld.trust,
        warnings=[*ld.warnings, *outdated_warnings(row, ld.model)],
        llm_rejected_edits=ld.llm_rejected,
        applied_scan_id=row.applied_scan_id,
        applied_resume_id=row.applied_resume_id,
    )
