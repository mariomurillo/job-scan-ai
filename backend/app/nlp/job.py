"""Job description analysis: skills, title, education, seniority, other keywords."""

import re
from functools import lru_cache

from app.config import Settings
from app.errors import AppError
from app.nlp.education import detect_education
from app.nlp.keywords import extract_other_keywords
from app.nlp.matcher import Matcher
from app.nlp.normalize import normalize_text
from app.nlp.sections import Sections, detect_sections
from app.nlp.seniority import detect_seniority
from app.nlp.taxonomy import load_taxonomy
from app.nlp.tokenize import tokenize
from app.schemas.job import JobAnalysis, JobSkill

_CATEGORY_ORDER = {"hard": 0, "soft": 1, "other": 2}


@lru_cache(maxsize=1)
def _min_chars() -> int:
    return Settings().min_job_text_chars


def _in(ranges: list[tuple[int, int]], pos: int) -> bool:
    return any(s <= pos < e for s, e in ranges)


def _importance(count: int, boosted: bool, sections_detected: bool) -> float:
    b = 1.0 if boosted else (0.0 if sections_detected else 0.5)
    return round(0.5 + 0.3 * min(count, 4) / 4 + 0.2 * b, 2)


def _detect_title(text: str) -> str | None:
    bases = set(load_taxonomy().job_titles["base"])
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        line = re.split(r" - | \| |\(", line)[0].strip()
        words = line.split()
        if 0 < len(words) <= 8 and any(re.sub(r"\W", "", w.lower()) in bases for w in words):
            return line
        return None
    return None


def _language_ok(text: str) -> bool:
    toks = [t.lower for t in tokenize(text) if t.lower.isalpha()]
    if not toks:
        return False
    sw = load_taxonomy().stopwords
    return sum(1 for t in toks if t in sw) / len(toks) >= 0.2


def _skill_spans(text: str, sec: Sections, title: str | None) -> list[JobSkill]:
    tax = load_taxonomy()
    title_set = {m.canonical for m in tax.matcher.find(title)} if title else set()
    by_canon: dict[str, list[tuple[int, int]]] = {}
    for m in tax.matcher.find(text):
        if _in(sec.ignored, m.start):
            continue
        by_canon.setdefault(m.canonical, []).append((m.start, m.end))
    out: list[JobSkill] = []
    for canon, spans in by_canon.items():
        e = tax.skills[canon]
        req = any(_in(sec.required, s) for s, _ in spans)
        out.append(
            JobSkill(
                canonical=canon,
                display=e.display,
                category=e.category,
                aliases=list(e.aliases),
                jd_count=len(spans),
                jd_spans=spans,
                importance=_importance(len(spans), req or canon in title_set, sec.detected),
                in_required_section=req,
            )
        )
    return out


def analyze_job(text: str, job_title: str | None = None, company: str | None = None) -> JobAnalysis:
    text = normalize_text(text)
    if len(text) < _min_chars():
        raise AppError(
            "job_text_too_short",
            "The job description is too short to analyze.",
            field="job_text",
        )
    sec = detect_sections(text)
    title_src = "none"
    title = job_title.strip() if job_title and job_title.strip() else None
    if title:
        title_src = "user"
    else:
        title = _detect_title(text)
        if title:
            title_src = "detected"
    skills = _skill_spans(text, sec, title)
    blocked = [sp for s in skills for sp in s.jd_spans] + list(sec.ignored)
    if title:
        i = text.lower().find(title.lower())
        while i >= 0:
            blocked.append((i, i + len(title)))
            i = text.lower().find(title.lower(), i + len(title))
    for kw in extract_other_keywords(text, blocked, sec.required, load_taxonomy().stopwords):
        skills.append(
            JobSkill(
                canonical=kw.canonical,
                display=kw.display,
                category="other",
                aliases=[kw.display.lower()],
                jd_count=kw.count,
                jd_spans=kw.spans,
                importance=_importance(kw.count, kw.in_required, sec.detected),
                in_required_section=kw.in_required,
            )
        )
    skills.sort(key=lambda s: (_CATEGORY_ORDER[s.category], -s.importance, s.canonical))
    warnings: list[str] = []
    if not _language_ok(text):
        warnings.append("language_not_supported")
    if not any(s.category in ("hard", "soft") for s in skills):
        warnings.append("no_skills_detected")
    return JobAnalysis(
        text=text,
        job_title=title,
        job_title_source=title_src,
        company=company,
        skills=skills,
        education=detect_education(text),
        seniority=detect_seniority(text, title),
        warnings=warnings,
    )


def count_term(text: str, skill: JobSkill) -> list[tuple[int, int]]:
    """Spans of `skill` in `text` (same procedure as analyze_job, restricted to its aliases)."""
    if skill.category == "other":
        # "other" terms match by the stem sequence of their words
        aliases = [skill.display.lower(), skill.canonical]
        matcher = Matcher([(skill.canonical, aliases, [])], stem_min_len=0, derivational=True)
    else:
        ci = [a for a in skill.aliases if a == a.lower()]
        # e.g. GitHub/GitLab in a resume count as Git (resume-side only, never extracted from a JD)
        ci += list(load_taxonomy().credit_aliases.get(skill.canonical, ()))
        cs = [a for a in skill.aliases if a != a.lower()]
        no_stem = load_taxonomy().exact_only
        matcher = Matcher([(skill.canonical, ci, cs)], exact_only=no_stem)
    return [(m.start, m.end) for m in matcher.find(text)]
