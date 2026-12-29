"""Create, read, decide, regenerate and delete rewrite drafts (plan 16e)."""

import json
import logging
import time
import uuid
from dataclasses import dataclass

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
from app.rewrite import assess_trust
from app.rewrite.checker import verify_item
from app.rewrite.enforce import enforce_draft
from app.rewrite.engine import generate_draft
from app.rewrite.fact_revalidate import revalidate_facts
from app.rewrite.fit_pages import refresh
from app.rewrite.llm_step import (
    LlmOutcome,
    apply_llm_edits,
    build_synthesized_summary_draft,
    detach_superseded_item_changes,
    restore_skill_categorization,
)
from app.rewrite.normalize import squash
from app.rewrite.render import render_text
from app.rewrite.report_items import build_report_items
from app.rewrite.rescore import estimate_scores
from app.rewrite.skills_audit import find_unbacked_skills
from app.rewrite.types import (
    REFUSAL_LANGUAGE,
    REFUSAL_TRUST,
    ReportItem,
    RewriteOptions,
    RewriteResult,
    ScoreEstimate,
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
    Change,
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
from app.schemas.rewrite import Decision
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
        polish_user_facts=o.polish_user_facts,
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
    *, use_llm: bool = False,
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
            "use_llm": bool(use_llm),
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
        logger.warning(
            "event=rewrite_llm operation=rewrite stage=configuration "
            "outcome=omitted reason=provider_unavailable"
        )
        raise unavailable
    r = resolve(db, settings, keys)
    if not r.usable:
        logger.warning(
            "event=rewrite_llm operation=rewrite stage=configuration "
            "outcome=omitted reason=provider_unavailable"
        )
        raise unavailable
    if r.is_remote and not r.resume_consent:
        logger.info(
            "event=rewrite_llm operation=rewrite stage=configuration "
            "outcome=omitted reason=consent_required"
        )
        raise AppError(
            "resume_consent_required",
            "Sending your resume to this provider needs your explicit consent.",
            409,
            "use_llm",
        )
    comp = get_completer(r)
    if comp is None:
        logger.warning(
            "event=rewrite_llm operation=rewrite stage=configuration "
            "outcome=omitted reason=provider_unavailable"
        )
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
        result,
        doc,
        model,
        job,
        comp,
        excluded=set(ex),
        user_facts=facts,
        allow_likely=options.allow_likely,
        user_location=location,
        options=options,
    )


def create(
    db: Session, settings: Settings, scan_id: str, body: RewriteCreate,
    keys: KeyStore | None = None,
) -> RewriteOut:  # fmt: skip
    t0 = time.perf_counter()
    if body.use_llm:
        logger.info("event=rewrite_llm operation=rewrite stage=configuration outcome=attempted")
        comp = _completer(db, settings, keys)
    else:
        comp = None
        logger.debug(
            "event=rewrite_llm operation=rewrite stage=configuration "
            "outcome=omitted reason=disabled"
        )
    options = _options(body)
    scan, resume, doc, model, job, ex, result = _generate(db, settings, scan_id, options)
    facts, warns, limit = _copied_facts(db, body, resume.id, result.draft, model, job)
    loc, loc_warns = _copied_location(db, body, resume.id, doc)
    warns = [*warns, *loc_warns]
    if facts or loc:
        scan, resume, doc, model, job, ex, result = _generate(
            db, settings, scan_id, options, facts, loc
        )
    llm_started = time.perf_counter()
    llm = _llm_step(comp, doc, model, job, ex, facts, result, options, loc)
    if llm is not None:
        result = llm.result
        warns = [*warns, *llm.warnings]
        logger.info(
            "event=rewrite_llm operation=rewrite stage=complete "
            "outcome=%s accepted=%d rejected=%d duration_ms=%.0f",
            "accepted" if llm.accepted else ("fallback" if llm.rejected else "unchanged"),
            llm.accepted,
            llm.rejected,
            (time.perf_counter() - llm_started) * 1000,
        )
    now = now_iso()
    row = Rewrite(id=str(uuid.uuid4()), scan_id=scan.id, resume_id=resume.id, created_at=now)
    row.updated_at, row.status, row.max_facts = now, "draft", limit
    _fill(
        row,
        doc.text,
        model,
        result,
        options,
        assess_trust(doc, model),
        facts,
        warns,
        loc,
        doc.contact.has_address,
        use_llm=bool(body.use_llm),
    )
    if (llm is not None and llm.accepted) or any(i.origin == "llm" for i in result.draft.items):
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
        "event=rewrite_create operation=rewrite stage=complete outcome=success duration_ms=%.0f "
        "changes=%d gaps=%d violations=%d llm=%s",
        (time.perf_counter() - t0) * 1000,
        len(result.draft.changes),
        len(result.draft.gaps),
        len(result.draft.violations),
        "accepted" if llm and llm.accepted else ("rejected" if llm and llm.rejected else "unused"),
    )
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
        ld.length, ld.pages, ld.draft, ld.model, preview, ld.options.page_size, ld.facts
    )
    out = store.to_out(ld, preview, job)
    out.report_items = _report_items(db, row, ld, job, ex, preview)
    out.unbacked_skills = find_unbacked_skills(out.items, out.changes)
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
    if store.outdated_warnings(row, ld.model):
        raise AppError("rewrite_outdated", "Regenerate this draft first.", 409)
    resume = db.get(Resume, row.resume_id)
    assert resume is not None
    _doc, model = src.load_source(resume, settings)
    if model.model_dump_json() != row.model_json:
        raise AppError("rewrite_outdated", "Regenerate this draft first.", 409)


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
    live = {
        i.user_fact_id
        for i in out[-1].draft.items
        if i.op == "rephrase" or (i.op == "user_fact" and i.decision != "rejected")
    }
    gone = [f.id for f in kept if f.id not in live]
    if gone:  # the verifier reverted it or there was nowhere to put it: once, no loop
        kept = [f for f in kept if f.id in live]
        dropped = [*dropped, *gone]
        out = run(kept)
    return out, kept, dropped


def _extract_prior_llm(
    old_draft: ResumeDraft, old_model: ResumeModel
) -> tuple[
    dict[tuple[str, tuple[str, ...]], tuple[DraftItem, Decision]],
    dict[str, tuple[DraftItem, Decision]],
    tuple[DraftItem, Decision, list[str]] | None,
    int,
]:
    """Capture prior verified LLM edits + decisions so `rebuild()` can re-attach them."""
    llm_change_decision: dict[str, Decision] = {}
    for ch in old_draft.changes:
        if ch.op in ("rephrase", "compose_summary", "normalize_heading"):
            for iid in ch.item_ids:
                llm_change_decision[iid] = ch.decision

    source_edits: dict[tuple[str, tuple[str, ...]], tuple[DraftItem, Decision]] = {}
    fact_edits: dict[str, tuple[DraftItem, Decision]] = {}
    summary_edit: tuple[DraftItem, Decision, list[str]] | None = None
    untrackable_count = 0

    for it in old_draft.items:
        if it.origin != "llm":
            continue
        dec_state: Decision = llm_change_decision.get(it.id, it.decision)
        if it.op == "rephrase" and it.user_fact_id is not None:
            fact_edits[it.user_fact_id] = (it, dec_state)
            continue
        if it.op == "rephrase" and it.sources:
            source_edits[(it.role, tuple(it.sources))] = (it, dec_state)
            continue
        if it.role == "summary" and it.op == "compose_summary":
            old_sum_spans = [
                s
                for s in it.sources
                if s in old_model.spans and old_model.spans[s].kind == "summary_sentence"
            ]
            summary_edit = (it, dec_state, old_sum_spans)
            continue
        if it.role != "skill_group_label" or it.op != "normalize_heading":
            untrackable_count += 1

    expected = (
        len(source_edits)
        + len(fact_edits)
        + (1 if summary_edit is not None else 0)
        + untrackable_count
    )
    return source_edits, fact_edits, summary_edit, expected


def _reattach_prior_llm(
    new_draft: ResumeDraft,
    doc: ParsedDocument,
    model: ResumeModel,
    job: JobAnalysis,
    ex: set[str],
    options: RewriteOptions,
    facts: list[UserFact],
    loc: UserLocation | None,
    source_edits: dict[tuple[str, tuple[str, ...]], tuple[DraftItem, Decision]],
    fact_edits: dict[str, tuple[DraftItem, Decision]],
    summary_edit: tuple[DraftItem, Decision, list[str]] | None,
    expected_count: int,
) -> tuple[ResumeDraft, ScoreEstimate | None, bool]:
    """Re-attach prior LLM edits onto `new_draft`, re-verifying through `enforce_draft`."""
    if expected_count == 0:
        return new_draft, None, False

    active_source = dict(source_edits)
    active_facts = dict(fact_edits)
    active_summary = summary_edit

    for _ in range(expected_count + 1):
        attached_ids: dict[str, Decision] = {}
        replaced_item_ids: set[str] = set()
        items: list[DraftItem] = []
        base_by_id: dict[str, DraftItem] = {}

        for cur in new_draft.items:
            if (
                cur.user_fact_id is not None
                and cur.user_fact_id in active_facts
                and cur.role == "bullet"
            ):
                old_it, dec_state = active_facts[cur.user_fact_id]
                upd = cur.model_copy(
                    update={
                        "text": old_it.text,
                        "op": "rephrase",
                        "origin": "llm",
                        "decision": dec_state,
                        "reason": old_it.reason,
                        "implication": None,
                    }
                )
                items.append(upd)
                base_by_id[cur.id] = cur
                replaced_item_ids.add(cur.id)
                attached_ids[cur.id] = dec_state
                continue
            key = (cur.role, tuple(cur.sources))
            if cur.sources and cur.op != "drop" and key in active_source:
                old_it, dec_state = active_source[key]
                upd = cur.model_copy(
                    update={
                        "text": old_it.text,
                        "op": "rephrase",
                        "origin": "llm",
                        "decision": dec_state,
                        "reason": old_it.reason,
                        "implication": None,
                    }
                )
                items.append(upd)
                base_by_id[cur.id] = cur
                replaced_item_ids.add(cur.id)
                attached_ids[cur.id] = dec_state
                continue
            items.append(cur)

        changes = detach_superseded_item_changes(list(new_draft.changes), replaced_item_ids)
        next_c = max((int(c.id[1:]) for c in changes if c.id[1:].isdigit()), default=0)
        for offset, (iid, dec_state) in enumerate(attached_ids.items(), 1):
            cur_base = base_by_id[iid]
            upd_item = next(i for i in items if i.id == iid)
            if cur_base.user_fact_id is None:
                before_txt = squash(
                    " ".join(model.spans[s].text for s in cur_base.sources if s in model.spans)
                )
            else:
                before_txt = cur_base.text
            changes.append(
                Change(
                    id=f"c{next_c + offset}",
                    op="rephrase",
                    item_ids=[iid],
                    sources=list(upd_item.sources),
                    before=before_txt,
                    after=upd_item.text,
                    reason=upd_item.reason,
                    decision=dec_state,
                )
            )

        cand = new_draft.model_copy(update={"items": items, "changes": changes})
        summary_id: str | None = None
        if active_summary is not None and options.compose_summary:
            old_sum_it, sum_dec, old_sum_spans = active_summary
            cur_sum_spans = [s for s in model.summary if s in model.spans]
            if sorted(old_sum_spans) == sorted(cur_sum_spans):
                built = build_synthesized_summary_draft(
                    cand,
                    model,
                    old_sum_it.text,
                    decision=sum_dec,
                    reason=old_sum_it.reason,
                )
                if built is not None:
                    cand, summary_id = built
                    attached_ids[summary_id] = sum_dec

        if not attached_ids:
            return new_draft, None, True

        # Rejected proposals are replaced by their originals during draft verification.
        # Verify them separately so the stored proposals are still safe to review.
        invalid_rejected = {
            it.id
            for it in cand.items
            if it.id in attached_ids
            and it.decision == "rejected"
            and verify_item(it, model, job, user_facts=facts, user_location=loc)
        }
        checked = enforce_draft(
            cand,
            model,
            job,
            allow_likely=options.allow_likely,
            complete=True,
            user_facts=facts,
            user_location=loc,
        )
        if checked.failed:
            if summary_id is not None:
                active_summary = None
                continue
            return new_draft, None, True

        newly_rejected = invalid_rejected
        by_checked = {i.id: i for i in checked.items}
        for iid, wanted_dec in attached_ids.items():
            chk_it = by_checked.get(iid)
            if chk_it is None or (wanted_dec != "rejected" and chk_it.decision == "rejected"):
                newly_rejected.add(iid)

        if newly_rejected:
            for iid in newly_rejected:
                if iid == summary_id:
                    active_summary = None
                    continue
                original = base_by_id[iid]
                if original.user_fact_id is not None:
                    active_facts.pop(original.user_fact_id, None)
                else:
                    active_source.pop((original.role, tuple(original.sources)), None)
            continue

        scores = estimate_scores(
            doc,
            model,
            checked,
            job,
            ex,
            allow_likely=options.allow_likely,
            user_facts=facts,
            user_location=loc,
        )
        any_dropped = len(attached_ids) < expected_count
        return checked, scores, any_dropped

    return new_draft, None, True


@dataclass
class PreparedRebuild:
    """A fully rebuilt draft that has not been written to the database."""

    row: Rewrite
    job: JobAnalysis
    excluded: frozenset[str]
    dropped_fact_count: int


def prepare_rebuild(
    db: Session, settings: Settings, row: Rewrite, facts: list[UserFact],
    location: UserLocation | None | object = _KEEP, must_keep: str | None = None,
) -> PreparedRebuild:  # fmt: skip
    """Regenerate with `facts`, keeping non-LLM change decisions and verified prior LLM edits.

    Facts are revalidated first; each one dropped adds a `fact_dropped` warning. If `must_keep`
    (a just-added fact) is dropped, raises `fact_rejected` before anything is persisted."""
    # Construct a detached candidate. All rebuild helpers below operate on this
    # candidate; the ORM row remains untouched until `rebuild` commits it.
    candidate_values = {col.name: getattr(row, col.name) for col in Rewrite.__table__.columns}
    candidate_row = Rewrite(**candidate_values)
    raw_meta = json.loads(row.options_json) if row.options_json else {}
    prior_use_llm = bool(raw_meta.get("use_llm", False))
    ld = store.load(row)
    source_edits, fact_edits, summary_edit, expected_llm = _extract_prior_llm(ld.draft, ld.model)
    loc = ld.location if location is _KEEP else location
    assert loc is None or isinstance(loc, UserLocation)
    out, kept_facts, dropped_ids = _build_with_facts(db, settings, row, ld, facts, loc, must_keep)
    scan, _res, doc, model, job, ex, result = out
    if must_keep and must_keep in dropped_ids:
        raise AppError("fact_rejected", "This fact did not pass verification.", 422)
    facts = kept_facts
    llm_item_ids = {it.id for it in ld.draft.items if it.origin == "llm"}
    kept = {
        (c.id, c.op, tuple(c.sources)): c.decision
        for c in ld.draft.changes
        if c.decision in ("accepted", "rejected")
        and llm_item_ids.isdisjoint(c.item_ids)
        and not (location is not _KEEP and c.id == "c_location")
    }
    new = result.draft
    assert new is not None
    wanted = [
        {"change_id": c.id, "decision": kept[key]}
        for c in new.changes
        if (key := (c.id, c.op, tuple(c.sources))) in kept
    ]
    if wanted:
        try:
            new = dec.apply_patch(
                new, RewritePatch.model_validate({"decisions": wanted}), model, job,
                allow_likely=ld.options.allow_likely, user_facts=facts, user_location=loc,
            )  # fmt: skip
        except AppError:
            new = result.draft  # keep the fresh draft with its own defaults
    assert new is not None
    reattached_draft, new_scores, llm_was_dropped = _reattach_prior_llm(
        new,
        doc,
        model,
        job,
        set(ex),
        ld.options,
        facts,
        loc,
        source_edits,
        fact_edits,
        summary_edit,
        expected_llm,
    )
    if any(i.origin == "llm" and i.role == "skill_group_label" for i in ld.draft.items):
        categorized = restore_skill_categorization(ld.draft, reattached_draft)
        if categorized is not None:
            candidate, label_ids = categorized
            labels = set(label_ids)
            invalid_labels = any(
                verify_item(i, model, job, user_facts=facts, user_location=loc)
                for i in candidate.items
                if i.id in labels
            )
            if not invalid_labels:
                checked = enforce_draft(
                    candidate, model, job, allow_likely=ld.options.allow_likely,
                    complete=True, user_facts=facts, user_location=loc,
                )  # fmt: skip
                if not checked.failed and not checked.violations:
                    reattached_draft = checked
                    new_scores = estimate_scores(
                        doc, model, checked, job, set(ex), allow_likely=ld.options.allow_likely,
                        user_facts=facts, user_location=loc,
                    )  # fmt: skip
        llm_was_dropped |= not any(
            i.origin == "llm" and i.role == "skill_group_label" for i in reattached_draft.items
        )
    result.draft = reattached_draft
    if new_scores is not None:
        result.scores = new_scores
    warns = ["fact_dropped"] * len(dropped_ids)
    if llm_was_dropped:
        warns.append("llm_edits_dropped")
    _fill(
        candidate_row,
        doc.text,
        model,
        result,
        ld.options,
        assess_trust(doc, model),
        facts,
        warns,
        loc,
        doc.contact.has_address,
        use_llm=prior_use_llm,
    )
    if any(i.origin == "llm" for i in result.draft.items):
        candidate_row.engine = "deterministic+llm"
    if "llm_rejected_edits" in raw_meta:
        _set_llm_meta(candidate_row, raw_meta["llm_rejected_edits"])
    candidate_row.updated_at = now_iso()
    return PreparedRebuild(candidate_row, job, frozenset(ex), len(dropped_ids))


def rebuild(
    db: Session, settings: Settings, row: Rewrite, facts: list[UserFact],
    location: UserLocation | None | object = _KEEP, must_keep: str | None = None,
) -> RewriteOut:  # fmt: skip
    prepared = prepare_rebuild(db, settings, row, facts, location, must_keep)
    candidate = prepared.row
    for col in Rewrite.__table__.columns:
        if col.name != "id":
            setattr(row, col.name, getattr(candidate, col.name))
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    logger.info("event=rewrite_regenerate operation=rewrite outcome=success")
    return view(db, row, prepared.job, set(prepared.excluded))


def delete(db: Session, rid: str) -> None:
    row = store.get_row(db, rid)
    db.delete(row)
    db.commit()


__all__ = ["DraftItem", "create", "decide", "delete", "eligibility", "get", "regenerate"]
