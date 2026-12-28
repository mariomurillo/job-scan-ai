"""Plans 17b + 17c2: fit the draft to the word range and to two pages. Pure, deterministic.

Order: word-range drops, then (if the page estimate is over the target) the compact-density
change `c_density` (content untouched), then more drops. Nothing is forced when it cannot fit.
"""

from collections.abc import Sequence

from app.rewrite.config import DENSITY_CHANGE_ID, WORDS_MAX, WORDS_MIN
from app.rewrite.effective import effective_items
from app.rewrite.explain import (
    DENSITY_AFTER,
    DENSITY_BEFORE,
    REASON_DENSITY,
    REASON_DROP_PAGES,
)
from app.rewrite.export.density import density_of
from app.rewrite.export.layout import build_layout
from app.rewrite.export.metrics import estimate_pages, get_spec
from app.rewrite.length import measure, plain_text, plan_drops, undo_drops, words_of
from app.rewrite.relevance import WeightsLike
from app.rewrite.rescore import rescore_text
from app.rewrite.types import LengthInfo, PagesInfo
from app.schemas import Change, JobAnalysis, ResumeDraft, ResumeModel, UserFact


def pages_for(draft: ResumeDraft, model: ResumeModel, size: str, density: str) -> int:
    blocks = build_layout(draft, model)
    return max(
        estimate_pages(blocks, get_spec("docx", density), size).pages,
        estimate_pages(blocks, get_spec("pdf", density), size).pages,
    )


def accepted_view(draft: ResumeDraft) -> ResumeDraft:
    work = draft.model_copy(deep=True)
    for it in work.items:
        if it.decision == "pending":
            it.decision = "rejected"
    return work


def _density_change() -> Change:
    return Change(id=DENSITY_CHANGE_ID, op="normalize_format", before=DENSITY_BEFORE,
                  after=DENSITY_AFTER, reason=REASON_DENSITY, decision="pending")  # fmt: skip


def _score(draft: ResumeDraft, model: ResumeModel, job: JobAnalysis, ex: set[str]) -> int:
    text = plain_text(effective_items(draft.items, model))
    return rescore_text(text, job, ex)[0]


def _guard(
    draft: ResumeDraft, model: ResumeModel, job: JobAnalysis, ex: set[str], ids: list[str]
) -> None:
    """Never lower the estimated score: undo the last drops until it equals the no-drop score."""
    if not ids:
        return
    base = draft.model_copy(deep=True)
    undo_drops(base, ids)
    target = _score(base, model, job, ex)
    while ids and _score(draft, model, job, ex) < target:
        undo_drops(draft, [ids.pop()])


def fit_draft(
    draft: ResumeDraft, model: ResumeModel, job: JobAnalysis, weights: WeightsLike,
    ex: set[str], words_before: int, source_pages: int | None, size: str, target_pages: int,
) -> tuple[ResumeDraft, LengthInfo, PagesInfo]:  # fmt: skip
    """Return the draft with the proposed drops/density and the two info blocks."""
    work = draft.model_copy(deep=True)
    target = max(1, target_pages)
    pages_before = pages_for(work, model, size, "normal")
    len_ids: list[str] = []
    if WORDS_MIN <= words_before and words_of(work) > WORDS_MAX:
        len_ids = plan_drops(work, model, weights, lambda d: words_of(d) <= WORDS_MAX)
    pg_ids: list[str] = []
    density = False
    if pages_for(work, model, size, "normal") > target:
        work.changes.append(_density_change())
        density = True
        if pages_for(work, model, size, "compact") > target:
            pg_ids = plan_drops(
                work, model, weights, lambda d: pages_for(d, model, size, "compact") <= target,
                REASON_DROP_PAGES, already=len(len_ids),
            )  # fmt: skip
    _guard(work, model, job, ex, len_ids + pg_ids)
    alive = {c.id for c in work.changes}
    len_ids = [c for c in len_ids if c in alive]
    pg_ids = [c for c in pg_ids if c in alive]
    return (
        work,
        length_info(work, model, words_before, len_ids, _acc_words(work, model)),
        _pages_info(work, model, size, target, source_pages, pages_before, pg_ids, density),
    )


def _acc_words(draft: ResumeDraft, model: ResumeModel) -> int:
    return measure(plain_text(effective_items(accepted_view(draft).items, model)))


def length_info(
    draft: ResumeDraft, model: ResumeModel, before: int, ids: list[str], accepted: int
) -> LengthInfo:
    after_all = measure(plain_text(effective_items(draft.items, model)))
    if before < WORDS_MIN:
        status = "too_short_info"
    elif after_all <= WORDS_MAX:
        status = "fixed" if ids else "ok"
    else:
        status = "partly_fixed" if ids else "too_long_unfixable"
    return LengthInfo(
        words_before=before, words_after_all=after_all, words_after_accepted=accepted,
        status=status, drop_change_ids=ids,
    )  # fmt: skip


def _pages_info(
    draft: ResumeDraft, model: ResumeModel, size: str, target: int, source: int | None,
    est_before: int, ids: list[str], density: bool,
) -> PagesInfo:  # fmt: skip
    all_d = "compact" if density else "normal"
    after_all = pages_for(draft, model, size, all_d)
    cur = density_of(draft)
    if after_all <= target:
        status = "in_range" if est_before <= target else "fixed"
    else:
        status = "partly_fixed" if after_all < est_before else "too_long_unfixable"
    return PagesInfo(
        source_pages=source, estimated_before=est_before, estimated_after_all=after_all,
        estimated_after_accepted=pages_for(accepted_view(draft), model, size, cur),
        target=target, density=cur, status=status,
        drop_change_ids=ids, density_change_id=DENSITY_CHANGE_ID if density else None,
    )  # fmt: skip


def refresh(
    length: LengthInfo | None,
    pages: PagesInfo | None,
    draft: ResumeDraft,
    model: ResumeModel,
    preview: str,
    size: str,
    user_facts: Sequence[UserFact] = (),
) -> tuple[LengthInfo | None, PagesInfo | None]:
    """Recompute the decision-dependent numbers on every view (never persisted)."""
    accepted = accepted_view(draft)
    accepted.items = effective_items(accepted.items, model, user_facts)
    draft = draft.model_copy(update={"items": effective_items(draft.items, model, user_facts)})
    if length is not None:
        length = length.model_copy(update={
            "words_after_accepted": measure(preview),
            "words_after_all": measure(plain_text(draft.items)),
        })  # fmt: skip
    if pages is not None:
        pages = pages.model_copy(update={
            "density": density_of(draft),
            "estimated_after_all": pages_for(
                draft, model, size, "compact" if pages.density_change_id else "normal"
            ),
            "estimated_after_accepted": pages_for(
                accepted, model, size, density_of(draft)
            ),
        })  # fmt: skip
    return length, pages
