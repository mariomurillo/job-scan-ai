"""Fail-closed enforcement (plan 16b2): revert bad items, discard structurally bad drafts.

`enforce_draft` is the single entry point that 16c calls after generating, and that 16e must
call on every decision change and at export. It never raises and never returns a draft with
a violation left in its live (non-rejected) items.
"""

from collections.abc import Sequence

from app.nlp.implications import get_implications
from app.nlp.taxonomy import load_taxonomy
from app.rewrite.check_structure import STRUCTURAL
from app.rewrite.checker import GraphLoader, verify_draft
from app.rewrite.config import DENSITY_CHANGE_ID
from app.rewrite.explain import DENSITY_AFTER, DENSITY_BEFORE, ORDER_AFTER, ORDER_BEFORE
from app.rewrite.stuffing import term_counts
from app.schemas import Gap, JobAnalysis, ResumeDraft, ResumeModel, UserFact, UserLocation
from app.schemas.rewrite import DraftItem, Violation

FAILED = "rewrite_failed_verification"
FATAL = STRUCTURAL | {"model_mismatch"}
_MAX_ROUNDS = 6


def discard(draft: ResumeDraft, violations: list[Violation]) -> ResumeDraft:
    """The whole draft is dropped: nothing can be rendered or exported from it."""
    v = [*violations, Violation(code=FAILED, message="draft discarded by the verifier")]
    return draft.model_copy(
        update={"items": [], "changes": [], "dropped": [], "violations": v, "failed": True}
    )


def _reject_items(draft: ResumeDraft, ids: set[str]) -> None:
    for it in draft.items:
        if it.id in ids:
            it.decision = "rejected"
    for ch in draft.changes:
        if ids & set(ch.item_ids):
            ch.decision = "rejected"


def _to_gaps(
    draft: ResumeDraft, targets: set[str], job: JobAnalysis | None, model: ResumeModel
) -> None:
    skills = load_taxonomy().skills
    have = {g.canonical for g in draft.gaps}
    for imp in draft.implied:
        if imp.canonical in targets:
            imp.status = "rejected"
    for t in sorted(targets):
        if t in have or t not in skills or t in model.facts.skills:
            continue
        imp_w = next((s.importance for s in (job.skills if job else []) if s.canonical == t), 0.5)
        draft.gaps.append(
            Gap(
                canonical=t,
                display=skills[t].display,
                category=skills[t].category,
                importance=imp_w,
                suggestion="Implied by your resume, not verified. Only add it if you have it.",
            )
        )


def _overuse_victims(draft: ResumeDraft, token: str) -> set[str]:
    live = [i for i in draft.items if i.decision != "rejected" and i.op != "keep"]
    return {i.id for i in live if token in term_counts(i.text)}


def _targets(draft: ResumeDraft, ids: set[str]) -> set[str]:
    return {i.implication.target for i in draft.items if i.id in ids and i.implication}


def _round(
    draft: ResumeDraft, vs: list[Violation], job: JobAnalysis | None, model: ResumeModel
) -> bool:
    bad: set[str] = {v.item_id for v in vs if v.item_id}
    targets = _targets(draft, bad)
    for v in vs:
        if v.item_id is None and v.token:
            if v.code in ("keyword_overuse", "duplicate_skill"):
                victims = _overuse_victims(draft, v.token)
                bad |= victims
                targets |= _targets(draft, victims)
            elif v.code.startswith("implication_"):
                targets.add(v.token)
                bad |= {
                    i.id for i in draft.items if i.implication and i.implication.target == v.token
                }
    if not bad and not targets:
        return False
    _reject_items(draft, bad)
    _to_gaps(draft, targets, job, model)
    return True


def _format_changes(draft: ResumeDraft) -> list[Violation]:
    """A `normalize_format` change is either the builder's or the density one, exactly (17c2)."""
    out: list[Violation] = []
    for ch in draft.changes:
        if ch.op != "normalize_format" or ch.item_ids:
            continue
        if ch.id == DENSITY_CHANGE_ID:
            ok = ch.before == DENSITY_BEFORE and ch.after == DENSITY_AFTER
        else:
            ok = ch.before == "multi-column or table layout" or (
                ch.before == ORDER_BEFORE and ch.after == ORDER_AFTER
            )
        if not ok:
            ch.decision = "rejected"
            out.append(Violation(code="bad_format_change", message=ch.id))
    return out


def enforce_draft(
    draft: ResumeDraft,
    model: ResumeModel,
    job: JobAnalysis | None = None,
    *,
    graph_loader: GraphLoader = get_implications,
    allow_likely: bool = False,
    complete: bool = False,
    user_facts: Sequence[UserFact] = (),
    user_location: UserLocation | None = None,
) -> ResumeDraft:
    """Return a verified copy of `draft`; revert items on item-level violations, else discard."""
    work = draft.model_copy(deep=True)
    seen: list[Violation] = []
    try:
        for _ in range(_MAX_ROUNDS):
            vs = verify_draft(
                work,
                model,
                job,
                graph_loader=graph_loader,
                allow_likely=allow_likely,
                complete=complete,
                user_facts=user_facts,
                user_location=user_location,
            )
            if not vs:
                work.violations = seen + _format_changes(work)
                return work
            seen += [v for v in vs if v not in seen]
            if any(v.code in FATAL for v in vs) or not _round(work, vs, job, model):
                return discard(draft, seen)
    except Exception as exc:  # fail closed on any verifier bug
        return discard(draft, [*seen, Violation(code="verifier_error", message=type(exc).__name__)])
    return discard(draft, seen)


def recheck(
    draft: ResumeDraft, model: ResumeModel, job: JobAnalysis | None = None, **kw: object
) -> ResumeDraft:
    """Alias for callers that re-verify after a decision change or at export (plan 16e)."""
    return enforce_draft(draft, model, job, **kw)  # type: ignore[arg-type]


def live_items(draft: ResumeDraft) -> list[DraftItem]:
    return [i for i in draft.items if i.decision != "rejected"]
