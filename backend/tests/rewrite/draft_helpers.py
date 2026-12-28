"""Synthetic resumes and drafts for the checker tests (generated, no real personal data)."""
# ruff: noqa: E501

from app.nlp.implications import get_implications
from app.parsing import parse_resume
from app.parsing.sections import _classify
from app.rewrite import build_resume_model
from app.rewrite.check_structure import SECTION_RANK
from app.rewrite.recency import chronological_entry_ids
from app.schemas import DraftItem, JobAnalysis, ResumeDraft, ResumeModel, SourceSpan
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
    "entry_location": "entry_location", "entry_tech_stack": "entry_tech_stack", "bullet": "bullet",
    "skill_group_label": "skill_group_label", "skill_item": "skill",
    "education_line": "education", "cert_line": "cert", "project_line": "project",
    "other_line": "other", "heading": "heading",
}  # fmt: skip
SECTION = {
    "name": "contact",
    "headline": "contact",
    "contact": "contact",
    "summary_sentence": "summary",
    "skill_group_label": "skills",
    "skill_item": "skills",
    "entry_title": "experience",
    "entry_company": "experience",
    "entry_dates": "experience",
    "entry_location": "experience",
    "entry_tech_stack": "experience",
    "bullet": "experience",
    "project_line": "projects",
    "education_line": "education",
    "cert_line": "certifications",
    "other_line": "other",
}


def make_model(text: str = RESUME) -> ResumeModel:
    return build_resume_model(parse_resume(None, None, text))


def job(*canonicals: str) -> JobAnalysis:
    sk = [
        JobSkill(canonical=c, display=c.title(), category="hard", jd_count=2, importance=0.9)
        for c in canonicals
    ]
    return JobAnalysis(text="", skills=sk)


def _span_sections(model: ResumeModel) -> dict[str, str]:
    by_id: dict[str, str] = {}
    for sid in model.header:
        by_id[sid] = "contact"
    for sid in model.summary:
        by_id[sid] = "summary"
    for sid in model.skills:
        by_id[sid] = "skills"
    for sid in model.projects:
        by_id[sid] = "projects"
    for sid in model.education:
        by_id[sid] = "education"
    for sid in model.certifications:
        by_id[sid] = "certifications"
    for _, sids in model.other:
        for sid in sids:
            by_id[sid] = "other"
    for sid in model.unassigned:
        by_id[sid] = "other"
    for e in model.experience:
        for sid in (e.title, e.company, e.dates, e.location, *e.bullets, *e.tech_stack, *e.other):
            if sid:
                by_id[sid] = "experience"
    sec_by_idx: dict[int, str] = {}
    for sp in sorted(model.spans.values(), key=lambda s: s.start):
        if sp.kind != "heading" and sp.id not in model.section_overrides:
            sec_by_idx.setdefault(sp.section_index, by_id.get(sp.id, SECTION.get(sp.kind, "other")))
    out: dict[str, str] = {}
    for sid, sp in model.spans.items():
        if sid in model.section_overrides:
            out[sid] = model.section_overrides[sid]
        elif sid in by_id:
            out[sid] = by_id[sid]
        elif sp.entry_id is not None:
            out[sid] = "experience"
        elif sp.kind == "heading":
            out[sid] = sec_by_idx.get(sp.section_index) or _classify(sp.text, True) or "other"
        else:
            out[sid] = SECTION.get(sp.kind, "other")
    return out


def faithful(model: ResumeModel) -> ResumeDraft:
    """Every source span copied with `keep`, ordered by canonical ATS section & entry recency."""
    sec_of = _span_sections(model)
    lost = set(model.unassigned)
    entry_rank = {eid: idx for idx, eid in enumerate(chronological_entry_ids(model))}
    role_order = {
        "entry_title": 0,
        "entry_company": 1,
        "entry_location": 2,
        "entry_dates": 3,
        "other_line": 4,
        "bullet": 5,
        "entry_tech_stack": 6,
    }

    def _sort_key(sp: SourceSpan) -> tuple[int, int, int, int]:
        sec = sec_of[sp.id]
        s_rank = SECTION_RANK.get(sec, len(SECTION_RANK))
        if sec == "experience":
            if sp.kind == "heading":
                return (s_rank, -1, 0, sp.start)
            e_rank = entry_rank.get(sp.entry_id or "", len(entry_rank))
            return (s_rank, e_rank, role_order.get(sp.kind, 5), sp.start)
        if sec == "other":
            return (s_rank, 1 if sp.id in lost else 0, sp.section_index, sp.start)
        return (s_rank, 0 if sp.kind == "heading" else 1, sp.section_index, sp.start)

    items = []
    for n, sp in enumerate(sorted(model.spans.values(), key=_sort_key)):
        items.append(
            DraftItem(
                id=f"d{n}", section=sec_of[sp.id], entry_id=sp.entry_id,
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
