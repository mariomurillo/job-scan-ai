"""Deterministic rewrite engine (plan 16c). Pure: no network, no LLM, no clock, no randomness.

Public entry point: `generate_draft`. It refuses (structured result, no exception) when the
trust or language gate fails, builds the draft only through the closed list of operations,
and always runs `enforce_draft` on its own output before returning.
"""

from collections.abc import Sequence

from app.nlp.implications import get_implications
from app.rewrite.builder import Builder
from app.rewrite.enforce import enforce_draft
from app.rewrite.fit_pages import fit_draft
from app.rewrite.gaps import compute_gaps
from app.rewrite.headline import add_headline
from app.rewrite.hygiene import apply_hygiene
from app.rewrite.imply import apply_implications, implied_candidates
from app.rewrite.language import is_english
from app.rewrite.relevance import JobRelevanceScorer
from app.rewrite.reorder import reorder_bullets, reorder_skills
from app.rewrite.rescore import estimate_scores
from app.rewrite.summary import compose_summary
from app.rewrite.trust import assess_trust
from app.rewrite.types import (
    REFUSAL_LANGUAGE,
    REFUSAL_TRUST,
    REFUSAL_VERIFICATION,
    RewriteOptions,
    RewriteResult,
)
from app.rewrite.user_items import add_user_facts
from app.rewrite.user_location import add_user_location
from app.schemas import (
    JobAnalysis,
    ParsedDocument,
    ResumeDraft,
    ResumeModel,
    UserFact,
    UserLocation,
)
from app.scoring import match_skills


def _refuse(code: str, detail: list[str], options: RewriteOptions) -> RewriteResult:
    return RewriteResult(ok=False, refusal=code, refusal_detail=detail, options=options)


def generate_draft(
    doc: ParsedDocument,
    model: ResumeModel,
    job: JobAnalysis,
    options: RewriteOptions | None = None,
    excluded: frozenset[str] = frozenset(),
    user_facts: Sequence[UserFact] = (),
    user_location: UserLocation | None = None,
) -> RewriteResult:
    """Build, verify and re-score a draft. `excluded` are job skills the user excluded."""
    opts = options or RewriteOptions()
    trust = assess_trust(doc, model)
    if not trust.ok:
        return _refuse(REFUSAL_TRUST, [i.code for i in trust.blockers], opts)
    lang = is_english(doc.text)
    if not lang.ok:
        return _refuse(REFUSAL_LANGUAGE, ["language_not_english"], opts)
    ex = set(excluded)
    g = get_implications()
    scorer = JobRelevanceScorer.from_job(job, ex)
    b = Builder(doc, model)
    b.build_base()
    title_gap = add_headline(b, job)
    if opts.reorder_bullets:
        reorder_skills(b, scorer)
        reorder_bullets(b, scorer)
    # implied skills are always listed in `implied`; surfacing them is optional
    # a skill the user confirmed is direct evidence: it is not also surfaced as implied
    confirmed = {f.canonical for f in user_facts}
    cands = implied_candidates(b, job, g, ex | confirmed, opts.allow_likely) if g else []
    implied = apply_implications(b, cands, g, surface=opts.surface_implied) if g else []
    if opts.compose_summary:
        compose_summary(b, job, ex)
    apply_hygiene(b)
    matches = match_skills(job, doc, ex)
    gaps = compute_gaps(matches, model, g, allow_likely=opts.allow_likely)
    if title_gap is not None:
        gaps.insert(0, title_gap)
    draft = ResumeDraft(
        model_sha256=model.source_sha256, items=b.items, changes=b.changes, dropped=b.dropped,
        gaps=gaps, implied=implied, implications_version=g.version if g else "",
    )  # fmt: skip
    draft = add_user_facts(draft, user_facts, job, model)
    draft = add_user_location(draft, user_location)
    length = pages = None
    if opts.fit_length:
        src_pages = None if doc.source_type == "text" else doc.page_count
        draft, length, pages = fit_draft(
            draft, model, job, scorer, ex, doc.word_count, src_pages, opts.page_size,
            opts.max_pages_hint,
        )  # fmt: skip
    res = _finish(doc, model, job, draft, opts, ex, user_facts, user_location)
    return res.model_copy(update={"length": length, "pages": pages}) if res.ok else res


def _finish(
    doc: ParsedDocument,
    model: ResumeModel,
    job: JobAnalysis,
    draft: ResumeDraft,
    opts: RewriteOptions,
    ex: set[str],
    facts: Sequence[UserFact] = (),
    location: UserLocation | None = None,
) -> RewriteResult:
    checked = enforce_draft(
        draft,
        model,
        job,
        allow_likely=opts.allow_likely,
        complete=True,
        user_facts=facts,
        user_location=location,
    )
    if checked.failed:
        return RewriteResult(
            ok=False, refusal=REFUSAL_VERIFICATION, draft=checked, options=opts,
            refusal_detail=sorted({v.code for v in checked.violations}),
        )  # fmt: skip
    scores = estimate_scores(
        doc,
        model,
        checked,
        job,
        ex,
        allow_likely=opts.allow_likely,
        user_facts=facts,
        user_location=location,
    )
    return RewriteResult(ok=True, draft=checked, scores=scores, options=opts)
