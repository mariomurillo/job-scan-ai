"""Merge LLM-extracted skills into a JobAnalysis without trusting the model."""

import re

from app.llm.base import ExtractedSkill
from app.nlp.job import _CATEGORY_ORDER, _importance
from app.nlp.sections import detect_sections
from app.nlp.taxonomy import load_taxonomy
from app.schemas.job import JobAnalysis, JobSkill

MAX_ADDED = 30
MIN_LEN, MAX_LEN = 2, 40


def spans(text: str, name: str) -> list[tuple[int, int]]:
    pat = re.compile(r"(?<!\w)" + re.escape(name) + r"(?!\w)", re.IGNORECASE)
    return [(m.start(), m.end()) for m in pat.finditer(text)]


_spans = spans  # backwards-compatible alias


def _find_other(job: JobAnalysis, key: str) -> JobSkill | None:
    for s in job.skills:
        if s.category == "other" and (
            s.canonical == key or s.display.lower() == key or key in (a.lower() for a in s.aliases)
        ):
            return s
    return None


def merge_llm_skills(job: JobAnalysis, extracted: list[ExtractedSkill]) -> JobAnalysis:
    tax = load_taxonomy()
    sec = detect_sections(job.text)
    seen = {s.canonical for s in job.skills}
    added = 0
    for item in extracted:
        name = item.name.strip()
        key = name.lower()
        if not MIN_LEN <= len(name) <= MAX_LEN or key not in job.text.lower():
            continue
        if tax.matcher.find(name):
            continue
        existing = _find_other(job, key)
        if existing is not None:
            existing.category = item.category
            continue
        if key in seen or added >= MAX_ADDED:
            continue
        found = spans(job.text, name)
        if not found:
            continue
        req = any(s <= p < e for p in (sp[0] for sp in found) for s, e in sec.required)
        job.skills.append(
            JobSkill(
                canonical=key,
                display=name,
                category=item.category,
                aliases=[key],
                jd_count=len(found),
                jd_spans=found,
                importance=_importance(len(found), req, sec.detected),
                in_required_section=req,
            )
        )
        seen.add(key)
        added += 1
    job.skills.sort(key=lambda s: (_CATEGORY_ORDER[s.category], -s.importance, s.canonical))
    return job
