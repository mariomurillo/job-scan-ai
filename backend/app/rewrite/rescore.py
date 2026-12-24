"""Before/after estimate: the SAME scoring functions as a real scan (plan 16c)."""

from collections.abc import Sequence

from app.checks import run_checks
from app.parsing import parse_resume
from app.rewrite.explain import DISCLAIMER, code_for, message_for
from app.rewrite.render import render_text
from app.rewrite.types import ScoreEstimate
from app.schemas import (
    JobAnalysis,
    ParsedDocument,
    ResumeDraft,
    ResumeModel,
    SkillMatch,
    UserFact,
    UserLocation,
)
from app.schemas.match import ScoreComponent
from app.scoring import compute_match_rate, match_skills


def score_document(
    doc: ParsedDocument, job: JobAnalysis, excluded: set[str]
) -> tuple[int, list[ScoreComponent], list[SkillMatch]]:
    skills = match_skills(job, doc, excluded)
    checks = run_checks(doc, job)
    rate, _band, breakdown = compute_match_rate(skills, checks, job)
    return rate, breakdown.components, skills


def rescore_text(
    text: str, job: JobAnalysis, excluded: set[str]
) -> tuple[int, list[ScoreComponent], list[SkillMatch]]:
    return score_document(parse_resume(None, None, text), job, excluded)


def estimate_scores(
    doc: ParsedDocument,
    model: ResumeModel,
    draft: ResumeDraft,
    job: JobAnalysis,
    excluded: set[str],
    *,
    allow_likely: bool = False,
    user_facts: Sequence[UserFact] = (),
    user_location: UserLocation | None = None,
) -> ScoreEstimate:
    """Return a ScoreEstimate. The draft is rendered and parsed like any uploaded resume."""
    before, comp_b, sk_b = score_document(doc, job, excluded)
    kw = {"allow_likely": allow_likely, "user_facts": user_facts, "user_location": user_location}
    t_all = render_text(draft, model, job, accepted_only=False, **kw)
    after_all, comp_a, sk_a = rescore_text(t_all, job, excluded)
    t_acc = render_text(draft, model, job, accepted_only=True, **kw)
    after_acc, _, _ = rescore_text(t_acc, job, excluded)
    after_res = resume_only_score(draft, model, job, excluded, after_acc, **kw)
    have_b = {s.canonical for s in sk_b if s.matched}
    now = {s.canonical for s in sk_a if s.matched and not s.excluded}
    implied = {i.canonical for i in draft.implied if i.status != "rejected"}
    gained = sorted(c for c in now - have_b if c not in implied)
    gained_implied = sorted(c for c in now - have_b if c in implied)
    missing = [s.display for s in sorted(sk_a, key=lambda s: (-s.importance, s.canonical))
               if not s.matched and not s.excluded]  # fmt: skip
    code = code_for(before, after_all)
    return ScoreEstimate(
        before=before, after_all=after_all, after_accepted=after_acc,
        after_resume_only=after_res,
        components_before=comp_b, components_after=comp_a, gained=gained,
        gained_implied=gained_implied, still_missing=missing, message_code=code, 
        message=message_for(code, before, after_all, missing), disclaimer=DISCLAIMER,
    )  # fmt: skip


def resume_only_score(
    draft: ResumeDraft, model: ResumeModel, job: JobAnalysis, excluded: set[str],
    after_accepted: int, **kw: object,
) -> int:  # fmt: skip
    """Accepted-changes score with the user's own facts removed (same as after_accepted if none)."""
    if not any(i.op == "user_fact" and i.decision != "rejected" for i in draft.items):
        return after_accepted
    work = draft.model_copy(deep=True)
    for it in work.items:
        if it.op == "user_fact":
            it.decision = "rejected"
    return rescore_text(render_text(work, model, job, accepted_only=True, **kw), job, excluded)[0]
