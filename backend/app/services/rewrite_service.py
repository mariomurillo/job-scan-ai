"""Create, read, decide, regenerate and delete rewrite drafts (plan 16e)."""

import json
import logging
import time
import uuid

from sqlalchemy import literal_column, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import Resume, Rewrite
from app.errors import AppError
from app.llm import get_completer
from app.llm.base import TextCompleter
from app.llm.keys import KeyStore
from app.llm.registry import PROVIDERS
from app.llm.settings_store import resolve
from app.rewrite import assess_trust, config
from app.rewrite.engine import generate_draft
from app.rewrite.fact_revalidate import revalidate_facts
from app.rewrite.fit_pages import refresh
from app.rewrite.llm_step import LlmOutcome, apply_llm_edits
from app.rewrite.render import render_text
from app.rewrite.report_items import build_report_items
from app.rewrite.types import (
    REFUSAL_LANGUAGE,
    REFUSAL_TRUST,
    ReportItem,
    RewriteOptions,
    RewriteResult,
)
from app.rewrite.user_facts import DEFAULT_MAX_FACTS, HARD_MAX_FACTS, validate_fact
from app.rewrite.user_location import validate_location
from app.rewrite_api_schemas import (
    EligibilityOut,
    LlmEligibility,
    RewriteCreate,
    RewriteList,
    RewriteOut,
    RewritePatch,
    RewriteSummary,
)
from app.schemas import (
    CheckResult,
    DraftItem,
    JobAnalysis,
    ParsedDocument,
    ResumeDraft,
    ResumeModel,
    UserFact,
    UserLocation,
    UserLocationIn,
)
from app.services import rewrite_decisions as dec
from app.services import rewrite_source as src
from app.services import rewrite_store as store
from app.services.resume_service import now_iso
from app.services.rewrite_store import Loaded

logger = logging.getLogger("resumatch.rewrite")
MAX_DRAFTS_PER_SCAN = 5


def _options(body: RewriteCreate) -> RewriteOptions:
    o = body.options
    return RewriteOptions(
        reorder_bullets=o.reorder_bullets,
        compose_summary=o.compose_summary,
        surface_implied=o.surface_implied,
        allow_likely=o.allow_likely,
        condense=o.condense,
        fit_length=o.fit_length,
        page_size=o.page_size,
    )


def eligibility(db: Session, settings: Settings, keys: KeyStore, scan_id: str) -> EligibilityOut:
    scan = store.get_scan(db, scan_id)
    resume = db.get(Resume, scan.resume_id)
    assert resume is not None
    doc, model = src.load_source(resume, settings)
    trust = assess_trust(doc, model)
    r = resolve(db, settings, keys)
    local = None
    if r.is_remote or not r.usable:
        for pid, info in PROVIDERS.items():
            cand = resolve(db, settings, keys, pid)
            if info.adapter != "none" and cand.usable and not cand.is_remote:
                local = pid
                break
    return EligibilityOut(
        eligible=trust.ok,
        trust=trust,
        llm=LlmEligibility(
            available=trust.ok and r.usable,
            provider=r.provider,
            is_remote=r.is_remote,
            resume_consent=r.resume_consent,
            needs_resume_consent=r.usable and r.is_remote and not r.resume_consent,
            local_provider=local,
            reason=r.reason,
        ),
    )


def _generate(  # type: ignore[no-untyped-def]
    db: Session, settings: Settings, scan_id: str, options: RewriteOptions,
    facts: list[UserFact] | None = None, location: UserLocation | None = None,
):  # fmt: skip
    """Run the engine (with the user's facts); raises AppError on refusal."""
    scan = store.get_scan(db, scan_id)
    resume = db.get(Resume, scan.resume_id)
    assert resume is not None
    doc, model = src.load_source(resume, settings)
    job, ex = src.load_job(scan)
    return _run(scan, resume, doc, model, job, ex, options, facts, location)


def _run(  # type: ignore[no-untyped-def]
    scan, resume, doc, model, job, ex, options: RewriteOptions,
    facts: list[UserFact] | None = None, location: UserLocation | None = None,
):  # fmt: skip
    result = generate_draft(
        doc, model, job, options, ex, user_facts=facts or (), user_location=location
    )
    if not result.ok:
        if result.refusal in (REFUSAL_TRUST, REFUSAL_LANGUAGE):
            raise AppError(
                "rewrite_not_trustworthy",
                "This resume cannot be rewritten reliably.",
                422,
                "resume_id",
                {"blockers": result.refusal_detail},
            )
        raise AppError(
            "rewrite_failed_verification",
            "The generated draft failed verification.",
            422,
            None,
            {"violations": result.refusal_detail},
        )
    assert result.draft is not None and result.scores is not None
    return scan, resume, doc, model, job, ex, result


def _fill(  # type: ignore[no-untyped-def]
    row: Rewrite, doc_text: str, model, result, options, trust,
    facts: list[UserFact] | None = None, warnings: list[str] | None = None,
    location: UserLocation | None = None, has_address: bool = False,
) -> None:  # fmt: skip
    eng, tax, imp = store.current_versions()
    draft = result.draft
    row.engine, row.engine_version, row.taxonomy_version = "deterministic", eng, tax
    row.implications_version = draft.implications_version or imp
    row.source_sha256 = model.source_sha256
    row.model_sha256 = draft.model_sha256
    row.model_json = model.model_dump_json()
    row.draft_json = draft.model_dump_json()
    row.estimate_json = result.scores.model_dump_json()
    row.user_facts_json = json.dumps([f.model_dump() for f in facts or []])
    row.user_location_json = location.model_dump_json() if location else ""
    row.options_json = json.dumps(
        {
            "options": options.model_dump(),
            "trust": trust.model_dump(),
            "warnings": warnings or [],
            "source_text": doc_text,
            "has_address": has_address,
            "length": result.length.model_dump() if result.length else None,
            "pages": result.pages.model_dump() if result.pages else None,
        }
    )


def _set_llm_meta(row: Rewrite, rejected: int) -> None:
    meta = json.loads(row.options_json)
    meta["llm_rejected_edits"] = rejected
    row.options_json = json.dumps(meta)


def _copied_facts(
    db: Session, body: RewriteCreate, resume_id: str, base: ResumeDraft,
    model: ResumeModel, job: JobAnalysis,
) -> tuple[list[UserFact], list[str], int]:  # fmt: skip
    """Facts of another draft of the same resume, revalidated one by one (plans 16c2, 18c2).

    Also returns the facts limit to carry over (the source's, bounded by the hard max)."""
    if not body.copy_facts_from:
        return [], [], DEFAULT_MAX_FACTS
    other = store.get_row(db, body.copy_facts_from)
    if other.resume_id != resume_id:
        raise AppError("fact_source_mismatch", "That draft belongs to another resume.", 422,
                       "copy_facts_from")  # fmt: skip
    kept: list[UserFact] = []
    warns: list[str] = []
    limit = min(max(other.max_facts or DEFAULT_MAX_FACTS, DEFAULT_MAX_FACTS), HARD_MAX_FACTS)
    loaded = store.load(other)
    for f in loaded.facts:
        try:
            if f.needs_entry:
                raise AppError("fact_entry_required", "needs an experience", 422)
            good, gone = revalidate_facts([f], loaded.model, model, job)
            if gone:
                raise AppError("fact_dropped", "stale fact", 422)
            kept.append(validate_fact(good[0], base, model, job, kept, f.created_at, limit))
        except Exception:  # noqa: BLE001  (a stored fact never causes a 500)
            warns.append("fact_dropped")
    return kept, warns, limit


def _copied_location(
    db: Session, body: RewriteCreate, resume_id: str, doc: ParsedDocument
) -> tuple[UserLocation | None, list[str]]:
    """The location of another draft of the same resume, revalidated (plan 17a2)."""
    if not body.copy_facts_from:
        return None, []
    loc = store.load(store.get_row(db, body.copy_facts_from)).location
    if loc is None:
        return None, []
    try:
        inp = UserLocationIn(city=loc.city, region=loc.region, attested=True)
        return validate_location(inp, doc, loc.created_at), []
    except AppError:
        return None, ["location_dropped"]


def _completer(db: Session, settings: Settings, keys: KeyStore | None) -> TextCompleter:
    """The usable provider, or a 409 BEFORE anything is generated or sent (plan 16d)."""
    unavailable = AppError("llm_rewrite_unavailable", "LLM rewriting is not available.", 409)
    if keys is None:
        raise unavailable
    r = resolve(db, settings, keys)
    if not r.usable:
        raise unavailable
    if r.is_remote and not r.resume_consent:
        raise AppError(
            "resume_consent_required",
            "Sending your resume to this provider needs your explicit consent.",
            409,
            "use_llm",
        )
    comp = get_completer(r)
    if comp is None:
        raise unavailable
    return comp


def _llm_step(
    comp: TextCompleter | None,
    doc: ParsedDocument,
    model: ResumeModel,
    job: JobAnalysis,
    ex: frozenset[str],
    facts: list[UserFact],
    result: RewriteResult,
    options: RewriteOptions,
    location: UserLocation | None = None,
) -> LlmOutcome | None:
    if comp is None:
        return None
    return apply_llm_edits(
        result, doc, model, job, comp, excluded=set(ex), user_facts=facts,
        allow_likely=options.allow_likely, user_location=location,
    )  # fmt: skip


def create(
    db: Session, settings: Settings, scan_id: str, body: RewriteCreate,
    keys: KeyStore | None = None,
) -> RewriteOut:  # fmt: skip
    t0 = time.perf_counter()
    comp = _completer(db, settings, keys) if body.use_llm else None
    options = _options(body)
    scan, resume, doc, model, job, ex, result = _generate(db, settings, scan_id, options)
    facts, warns, limit = _copied_facts(db, body, resume.id, result.draft, model, job)
    loc, loc_warns = _copied_location(db, body, resume.id, doc)
    warns = [*warns, *loc_warns]
    if facts or loc:
        scan, resume, doc, model, job, ex, result = _generate(
            db, settings, scan_id, options, facts, loc
        )
    llm = _llm_step(comp, doc, model, job, ex, facts, result, options, loc)
    if llm is not None:
        result = llm.result
        warns = [*warns, *llm.warnings]
        logger.info(
            "llm_rewrite provider=%s accepted=%d rejected=%d codes=%s",
            getattr(comp, "name", "?"), llm.accepted, llm.rejected, sorted(set(llm.codes)),
        )  # fmt: skip
    now = now_iso()
    row = Rewrite(id=str(uuid.uuid4()), scan_id=scan.id, resume_id=resume.id, created_at=now)
    row.updated_at, row.status, row.max_facts = now, "draft", limit
    _fill(row, doc.text, model, result, options, assess_trust(doc, model), facts, warns, loc,
          doc.contact.has_address)  # fmt: skip
    if llm is not None and llm.accepted:
        row.engine = "deterministic+llm"
    _set_llm_meta(row, llm.rejected if llm else 0)
    try:
        old = db.scalars(
            select(Rewrite)
            .where(Rewrite.scan_id == scan.id, Rewrite.status == "draft")
            .order_by(Rewrite.created_at, literal_column("rowid"))
        ).all()
        for r in old[: max(0, len(old) - (MAX_DRAFTS_PER_SCAN - 1))]:
            db.delete(r)
        db.add(row)
        db.commit()
    except Exception:
        db.rollback()
        raise
    logger.info(
        "rewrite_id=%s scan_id=%s engine=deterministic changes=%d gaps=%d violations=%d ms=%.0f",
        row.id, scan.id, len(result.draft.changes), len(result.draft.gaps),
        len(result.draft.violations), (time.perf_counter() - t0) * 1000,
    )  # fmt: skip
    return view(db, row, job, ex)


def view(db: Session, row: Rewrite, job=None, ex=None) -> RewriteOut:  # type: ignore[no-untyped-def]
    ld = store.load(row)
    if job is None:
        job, ex = src.load_job(store.get_scan(db, row.scan_id))
    preview, est = dec.preview_and_estimate(
        ld.draft, ld.model, job, set(ex), ld.estimate,
        allow_likely=ld.options.allow_likely, user_facts=ld.facts, user_location=ld.location,
    )  # fmt: skip
    ld.estimate = est
    ld.length, ld.pages = refresh(
        ld.length, ld.pages, ld.draft, ld.model, preview, ld.options.page_size
    )
    out = store.to_out(ld, preview, job)
    out.report_items = _report_items(db, row, ld, job, ex, preview)
    return out


def _report_items(  # type: ignore[no-untyped-def]
    db: Session, row: Rewrite, ld: Loaded, job, ex, preview: str
) -> list[ReportItem]:
    """Plan 17d: computed on every view from the scan's stored checks; never persisted."""
    scan = store.get_scan(db, row.scan_id)
    checks = [CheckResult.model_validate(c) for c in json.loads(scan.report_json).get("checks", [])]
    kw = {"allow_likely": ld.options.allow_likely, "user_facts": ld.facts,
          "user_location": ld.location}  # fmt: skip

    def all_text() -> str:
        return render_text(ld.draft, ld.model, job, accepted_only=False, **kw)

    return build_report_items(
        checks, ld.draft, ld.length, ld.pages, ld.location, preview, all_text, job
    )


def get(db: Session, rid: str) -> RewriteOut:
    return view(db, store.get_row(db, rid))


def list_for_scan(db: Session, scan_id: str) -> RewriteList:
    store.get_scan(db, scan_id)
    rows = db.scalars(
        select(Rewrite).where(Rewrite.scan_id == scan_id).order_by(Rewrite.created_at.desc())
    ).all()
    items = []
    for r in rows:
        ld = store.load(r)
        items.append(
            RewriteSummary(
                id=r.id, scan_id=r.scan_id, status=r.status, engine=r.engine,
                created_at=r.created_at, updated_at=r.updated_at,
                before=ld.estimate.before, after_accepted=ld.estimate.after_accepted,
                after_all=ld.estimate.after_all, pending=dec.pending_count(ld.draft),
                applied_scan_id=r.applied_scan_id,
            )
        )  # fmt: skip
    return RewriteList(items=items)


def ensure_current(row: Rewrite, ld: Loaded, db: Session, settings: Settings) -> None:
    """409 rewrite_outdated when versions or the reparsed structure differ from the draft's."""
    if store.outdated_warnings(row):
        raise AppError("rewrite_outdated", "Regenerate this draft first.", 409)
    resume = db.get(Resume, row.resume_id)
    assert resume is not None
    _doc, model = src.load_source(resume, settings)
    if ld.model.model_version < config.MODEL_VERSION:  # pre-plan-19 draft: stays usable
        same = _legacy_dump(model) == _legacy_dump(ld.model)
    else:
        same = model.model_dump_json() == row.model_json
    if not same:
        raise AppError("rewrite_outdated", "Regenerate this draft first.", 409)


def _legacy_dump(model: ResumeModel) -> dict[str, object]:
    """Model JSON without the plan-19 fields, to compare against a pre-19 stored model."""
    out = model.model_dump(mode="json", exclude={"model_version", "section_overrides"})
    out.pop("promotion_skipped", None)
    for e in out["experience"]:
        e.pop("promoted", None)
    return out


def lock_check(row: Rewrite) -> None:
    if row.status == "applied":
        raise AppError("rewrite_locked", "This draft was already applied.", 409)


def decide(db: Session, settings: Settings, rid: str, patch: RewritePatch) -> RewriteOut:
    row = store.get_row(db, rid)
    lock_check(row)
    ld = store.load(row)
    ensure_current(row, ld, db, settings)
    job, ex = src.load_job(store.get_scan(db, row.scan_id))
    new = dec.apply_patch(
        ld.draft, patch, ld.model, job,
        allow_likely=ld.options.allow_likely, user_facts=ld.facts, user_location=ld.location,
    )  # fmt: skip
    row.draft_json = new.model_dump_json()
    row.updated_at = now_iso()
    db.commit()
    return view(db, row, job, ex)


def regenerate(db: Session, settings: Settings, rid: str) -> RewriteOut:
    row = store.get_row(db, rid)
    lock_check(row)
    return rebuild(db, settings, row, store.load(row).facts)


_KEEP: object = object()  # `rebuild` default: keep the stored location


def _build_with_facts(  # type: ignore[no-untyped-def]
    db: Session, settings: Settings, row: Rewrite, ld: Loaded, facts: list[UserFact],
    loc: UserLocation | None, must_keep: str | None,
):  # fmt: skip
    """Revalidate `facts` (R3) and generate; returns the engine tuple, kept facts, dropped ids."""
    scan = store.get_scan(db, row.scan_id)
    resume = db.get(Resume, scan.resume_id)
    assert resume is not None
    doc, model = src.load_source(resume, settings)
    job, ex = src.load_job(scan)
    kept, dropped = revalidate_facts(facts, ld.model, model, job)

    def run(fs: list[UserFact]):  # type: ignore[no-untyped-def]
        return _run(scan, resume, doc, model, job, ex, ld.options, fs, loc)

    try:
        out = run(kept)
    except AppError as exc:
        if exc.code != "rewrite_failed_verification" or not kept or must_keep:
            raise
        dropped, kept = [*dropped, *(f.id for f in kept)], []
        out = run(kept)
    live = {i.user_fact_id for i in out[-1].draft.items if i.op == "user_fact"}
    gone = [f.id for f in kept if f.id not in live]
    if gone:  # the verifier reverted it or there was nowhere to put it: once, no loop
        kept = [f for f in kept if f.id in live]
        dropped = [*dropped, *gone]
        out = run(kept)
    return out, kept, dropped


def rebuild(
    db: Session, settings: Settings, row: Rewrite, facts: list[UserFact],
    location: UserLocation | None | object = _KEEP, must_keep: str | None = None,
) -> RewriteOut:  # fmt: skip
    """Regenerate with `facts`, keeping decisions of the changes whose id is unchanged.

    Facts are revalidated first; each one dropped adds a `fact_dropped` warning. If `must_keep`
    (a just-added fact) is dropped, raises `fact_rejected` before anything is persisted."""
    ld = store.load(row)
    loc = ld.location if location is _KEEP else location
    assert loc is None or isinstance(loc, UserLocation)
    out, kept_facts, dropped_ids = _build_with_facts(db, settings, row, ld, facts, loc, must_keep)
    scan, _res, doc, model, job, ex, result = out
    if must_keep and must_keep in dropped_ids:
        raise AppError("fact_rejected", "This fact did not pass verification.", 422)
    facts = kept_facts
    kept = [
        {"change_id": c.id, "decision": c.decision}
        for c in ld.draft.changes
        if c.decision in ("accepted", "rejected")
        and not (location is not _KEEP and c.id == "c_location")
    ]
    new = result.draft
    assert new is not None
    known = {c.id for c in new.changes}
    wanted = [d for d in kept if d["change_id"] in known]
    if wanted:
        try:
            new = dec.apply_patch(
                new, RewritePatch.model_validate({"decisions": wanted}), model, job,
                allow_likely=ld.options.allow_likely, user_facts=facts, user_location=loc,
            )  # fmt: skip
        except AppError:
            new = result.draft  # keep the fresh draft with its own defaults
    result.draft = new
    dropped_llm = ["fact_dropped"] * len(dropped_ids)
    if any(i.origin == "llm" for i in ld.draft.items):
        dropped_llm.append("llm_edits_dropped")
    _fill(row, doc.text, model, result, ld.options, assess_trust(doc, model), facts, dropped_llm,
          loc, doc.contact.has_address)  # fmt: skip
    row.updated_at = now_iso()
    db.commit()
    logger.info(
        "rewrite_id=%s regenerated changes=%d facts=%d facts_dropped=%d",
        row.id, len(new.changes), len(facts), len(dropped_ids),
    )  # fmt: skip
    return view(db, row, job, ex)


def delete(db: Session, rid: str) -> None:
    row = store.get_row(db, rid)
    db.delete(row)
    db.commit()


__all__ = ["DraftItem", "create", "decide", "delete", "eligibility", "get", "regenerate"]
