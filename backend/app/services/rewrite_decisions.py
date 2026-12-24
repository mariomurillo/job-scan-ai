"""Applying review decisions to a draft, always through the verifier (plan 16e)."""

from collections.abc import Sequence

from app.errors import AppError
from app.rewrite.effective import is_additive
from app.rewrite.enforce import _to_gaps, enforce_draft
from app.rewrite.render import DraftRejected, render_text
from app.rewrite.rescore import rescore_text, resume_only_score
from app.rewrite.types import ScoreEstimate
from app.rewrite_api_schemas import RewritePatch
from app.schemas import Change, JobAnalysis, ResumeDraft, ResumeModel, UserFact, UserLocation


def restore_rejected_order(draft: ResumeDraft, model: ResumeModel) -> None:
    """A rejected `reorder` puts its items back in source order (order is list position)."""
    by_id = {i.id: p for p, i in enumerate(draft.items)}
    for ch in draft.changes:
        if ch.op != "reorder" or ch.decision != "rejected":
            continue
        slots = sorted(by_id[i] for i in ch.item_ids if i in by_id)
        group = [draft.items[p] for p in slots]

        def start(it, model=model):  # type: ignore[no-untyped-def]
            sp = [model.spans[s].start for s in it.sources if s in model.spans]
            return min(sp) if sp else 0

        for p, it in zip(slots, sorted(group, key=start), strict=True):
            draft.items[p] = it


def _set(ch: Change, draft: ResumeDraft, decision: str) -> None:
    ch.decision = decision  # type: ignore[assignment]
    for it in draft.items:
        if it.id in ch.item_ids:
            it.decision = decision  # type: ignore[assignment]
    for imp in draft.implied:
        if imp.change_id == ch.id:
            imp.status = "accepted" if decision == "accepted" else "rejected"


def apply_patch(
    draft: ResumeDraft, patch: RewritePatch, model: ResumeModel, job: JobAnalysis | None,
    *, allow_likely: bool, user_facts: Sequence[UserFact] = (),
    user_location: UserLocation | None = None,
) -> ResumeDraft:  # fmt: skip
    """Return the verified draft after the decisions, or raise a clear error (never a 500)."""
    if patch.accept_all and patch.reject_all:
        raise AppError("validation_error", "Choose accept_all or reject_all.", 422, "accept_all")
    work = draft.model_copy(deep=True)
    index = {c.id: c for c in work.changes}
    wanted: dict[str, str] = {}
    if patch.accept_all or patch.reject_all:
        d = "accepted" if patch.accept_all else "rejected"
        wanted = {c.id: d for c in work.changes if c.decision == "pending"}
    for dec in patch.decisions:
        if dec.change_id not in index:
            raise AppError("unknown_change", "Unknown change id.", 422, "decisions")
        wanted[dec.change_id] = dec.decision
    for cid, d in wanted.items():
        _set(index[cid], work, d)
        if d == "rejected":
            for imp in work.implied:
                if imp.change_id == cid:
                    _to_gaps(work, {imp.canonical}, job, model)
    restore_rejected_order(work, model)
    checked = enforce_draft(
        work,
        model,
        job,
        allow_likely=allow_likely,
        complete=True,
        user_facts=user_facts,
        user_location=user_location,
    )
    if checked.failed:
        raise AppError(
            "decision_conflict",
            "These decisions cannot be applied together; the draft was left unchanged.",
            422,
            "decisions",
            {
                "change_ids": sorted(wanted),
                "violations": sorted({v.code for v in checked.violations}),
            },
        )
    final = {c.id: c.decision for c in checked.changes}
    broken = sorted(c for c, d in wanted.items() if d == "accepted" and final.get(c) != "accepted")
    if broken:
        raise AppError(
            "decision_conflict",
            "Accepting these changes breaks the verification; the draft was left unchanged.",
            422,
            "decisions",
            {"change_ids": broken, "violations": sorted({v.code for v in checked.violations})},
        )
    return checked


def pending_count(draft: ResumeDraft) -> int:
    return sum(1 for c in draft.changes if c.decision == "pending")


def preview_and_estimate(
    draft: ResumeDraft, model: ResumeModel, job: JobAnalysis, excluded: set[str],
    est: ScoreEstimate, *, allow_likely: bool, user_facts: Sequence[UserFact] = (),
    user_location: UserLocation | None = None,
) -> tuple[str, ScoreEstimate]:  # fmt: skip
    """Accepted-only preview text and the estimate with a refreshed `after_accepted`."""
    try:
        kw = {
            "allow_likely": allow_likely,
            "user_facts": user_facts,
            "user_location": user_location,
        }
        text = render_text(draft, model, job, accepted_only=True, **kw)
    except DraftRejected as exc:
        raise AppError(
            "rewrite_failed_verification", "The draft failed verification.", 422
        ) from exc
    after = rescore_text(text, job, excluded)[0]
    res = resume_only_score(draft, model, job, excluded, after, **kw)
    return text, est.model_copy(update={"after_accepted": after, "after_resume_only": res})


__all__ = ["apply_patch", "is_additive", "pending_count", "preview_and_estimate"]
