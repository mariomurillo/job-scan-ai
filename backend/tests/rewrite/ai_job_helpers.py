"""Synthetic job description with AI-extracted skills (no network, no real data)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from draft_helpers import RESUME  # noqa: E402

from app.llm.base import ExtractedSkill  # noqa: E402
from app.llm.merge import merge_llm_skills  # noqa: E402
from app.nlp import analyze_job, normalize_text  # noqa: E402
from app.parsing import parse_resume  # noqa: E402
from app.rewrite import build_resume_model  # noqa: E402
from app.rewrite.engine import generate_draft  # noqa: E402

AI_HARD = ["JPA/Hibernate", "query optimization", "code-quality practices"]
AI_SOFT = ["cross-functional alignment", "stakeholder communication"]
JD_AI = (
    "Backend Engineer at Acme Corp. We use JPA/Hibernate, query optimization and "
    "code-quality practices daily. Terraform and AWS experience is required. "
    "You will favor cross-functional alignment and stakeholder communication "
    "across the platform team. "
    "Candidates with 10 years experience, a Bachelor's degree or Java 17 are welcome. "
    "Contact jane@example.com, www.example.com. Python 3.12, team of 12, Jan 2020, "
    "2019-2023, proven leader, MBA preferred, Senior level, k8s, S3 buckets."
)


def build(extra: list[tuple[str, str]] | None = None, jd: str = JD_AI):  # type: ignore[no-untyped-def]
    """Return (doc, model, job, base_draft) with a fake extractor record merged in."""
    doc = parse_resume(None, None, RESUME)
    model = build_resume_model(doc)
    job = analyze_job(normalize_text(jd), "Backend Engineer", "Acme Corp")
    items = [ExtractedSkill(name=n, category="hard") for n in AI_HARD]
    items += [ExtractedSkill(name=n, category="soft") for n in AI_SOFT]
    items += [ExtractedSkill(name=n, category=c) for n, c in extra or []]  # type: ignore[arg-type]
    job = merge_llm_skills(job, items)
    res = generate_draft(doc, model, job)
    assert res.ok and res.draft is not None
    return doc, model, job, res.draft
