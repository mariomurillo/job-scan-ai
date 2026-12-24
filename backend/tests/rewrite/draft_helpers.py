"""Synthetic resumes and drafts for the checker tests (generated, no real personal data)."""
# ruff: noqa: E501

from app.nlp.implications import get_implications
from app.parsing import parse_resume
from app.rewrite import build_resume_model
from app.schemas import DraftItem, JobAnalysis, ResumeDraft, ResumeModel
from app.schemas.job import JobSkill

RESUME = """Alex Sample
alex.sample@example.com | (555) 010-1111 | Denver, CO

SUMMARY
Backend engineer with seven years of experience building payment services. Focused on reliability and clear APIs.

EXPERIENCE
Senior Backend Engineer, Orbit Systems, Jan 2020 - Present
- Built services with Spring Boot and PostgreSQL that cut latency by 35% for 2M users.
- Led a team of 5 engineers and mentored three juniors.
Backend Developer, Lumen Works, 2016 - 2019
- Migrated a monolith to Docker and Kubernetes in 6 months.
- Wrote automated tests with pytest.

EDUCATION
B.S. Computer Science, Riverside University, 2015

SKILLS
Languages: Python, SQL, Go
Tools: Docker, Kubernetes, Git, Spring Boot
"""

ROLE = {
    "name": "name", "headline": "headline", "contact": "contact", "summary_sentence": "summary",
    "entry_title": "entry_title", "entry_company": "entry_company", "entry_dates": "entry_dates",
    "entry_location": "entry_location", "bullet": "bullet", "skill_item": "skill",
    "education_line": "education", "cert_line": "cert", "project_line": "project",
    "other_line": "other", "heading": "heading",
}  # fmt: skip
SECTION = {"summary_sentence": "summary", "bullet": "experience", "skill_item": "skills"}


def make_model(text: str = RESUME) -> ResumeModel:
    return build_resume_model(parse_resume(None, None, text))


def job(*canonicals: str) -> JobAnalysis:
    sk = [
        JobSkill(canonical=c, display=c.title(), category="hard", jd_count=2, importance=0.9)
        for c in canonicals
    ]
    return JobAnalysis(text="", skills=sk)


def faithful(model: ResumeModel) -> ResumeDraft:
    """Every source span copied with `keep`, in source order."""
    items = []
    for n, sp in enumerate(sorted(model.spans.values(), key=lambda s: s.start)):
        items.append(
            DraftItem(
                id=f"d{n}", section=SECTION.get(sp.kind, "other"), entry_id=sp.entry_id,
                role=ROLE[sp.kind], text=sp.text, sources=[sp.id], op="keep",
                decision="accepted", reason="Copied from your resume.",
            )
        )  # fmt: skip
    g = get_implications()
    return ResumeDraft(
        model_sha256=model.source_sha256, items=items,
        implications_version=g.version if g else "",
    )  # fmt: skip


def span(model: ResumeModel, needle: str) -> str:
    return next(s.id for s in model.spans.values() if needle in s.text)


def item(draft: ResumeDraft, model: ResumeModel, needle: str) -> DraftItem:
    sid = span(model, needle)
    return next(i for i in draft.items if i.sources == [sid])


def hop(a: str, b: str, tier: str = "strong"):  # type: ignore[no-untyped-def]
    from app.schemas import ImplicationHop

    return ImplicationHop(source=a, target=b, tier=tier, why="curated")  # type: ignore[arg-type]


def applied(anchor: str, target: str, form: str, chain, spans, n: int = 1):  # type: ignore[no-untyped-def]
    from app.schemas import AppliedImplication

    g = get_implications()
    return AppliedImplication(
        id=f"i{n}", target=target, chain=chain, anchor=anchor, anchor_spans=spans,
        form=form, data_version=g.version if g else "x",
    )  # type: ignore[arg-type]  # fmt: skip


SB_CHAIN = [hop("spring boot", "spring"), hop("spring", "java")]


def to_imply(it, text, form, spans=None, chain=None, target="java", anchor="spring boot"):  # type: ignore[no-untyped-def]
    """Turn an existing (bullet/summary) item into an `imply` item."""
    it.op, it.text, it.decision = "imply", text, "pending"
    it.implication = applied(
        anchor, target, form, chain or SB_CHAIN, it.sources if spans is None else spans
    )
    return it


def skill_imply(draft, model, text="Java", chain=None, target="java", anchor="spring boot"):  # type: ignore[no-untyped-def]
    """Append a `skills_item` implication right after its anchor skill item."""
    sid = next(
        s.id for s in model.spans.values() if s.kind == "skill_item" and s.text.lower() == anchor
    )
    it = DraftItem(
        id="imp1", section="skills", role="skill", text=text, sources=[sid], op="imply",
        decision="pending", reason="Implied.",
    )  # fmt: skip
    to_imply(it, text, "skills_item", [sid], chain, target, anchor)
    pos = next(n for n, i in enumerate(draft.items) if i.sources == [sid]) + 1
    draft.items.insert(pos, it)
    return it
