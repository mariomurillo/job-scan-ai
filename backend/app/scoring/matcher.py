"""Skill matching of a resume against the skills of a job description."""

from app.nlp import count_term
from app.schemas import JobAnalysis, JobSkill, ParsedDocument, SkillMatch

from .weights import CREDIT_DECIMALS, FREQUENCY_BONUS, FREQUENCY_CAP, STEM_MATCH_FACTOR


def _is_exact(text: str, span: tuple[int, int], skill: JobSkill) -> bool:
    surface = " ".join(text[span[0] : span[1]].lower().split())
    forms = {a.lower() for a in skill.aliases}
    forms.add(skill.display.lower())
    forms.add(skill.canonical.lower())
    return surface in forms


def credit_for(jd_count: int, resume_count: int, match_type: str) -> float:
    if resume_count <= 0 or match_type == "none":
        return 0.0
    base = STEM_MATCH_FACTOR if match_type == "stem" else 1.0
    target = max(1, min(jd_count, FREQUENCY_CAP))
    freq = min(resume_count, target) / target
    value = base * ((1 - FREQUENCY_BONUS) + FREQUENCY_BONUS * freq)
    return round(min(1.0, value), CREDIT_DECIMALS)


def match_skills(job: JobAnalysis, resume: ParsedDocument, excluded: set[str]) -> list[SkillMatch]:
    out: list[SkillMatch] = []
    for s in job.skills:
        spans = count_term(resume.text, s)
        if not spans:
            match_type = "none"
        elif any(_is_exact(resume.text, sp, s) for sp in spans):
            match_type = "exact"
        else:
            match_type = "stem"
        out.append(
            SkillMatch(
                canonical=s.canonical,
                display=s.display,
                category=s.category,
                jd_count=s.jd_count,
                resume_count=len(spans),
                matched=bool(spans),
                match_type=match_type,
                resume_spans=list(spans),
                jd_spans=list(s.jd_spans),
                importance=s.importance,
                excluded=s.canonical in excluded,
                credit=credit_for(s.jd_count, len(spans), match_type),
            )
        )
    return out
