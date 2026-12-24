"""Checks that compare the resume against the job: title, dates, education."""

import re
from typing import Any

from app.checks.base import make, section_or_all, section_text
from app.checks.dates import GOOD_FORMATS, find_dates
from app.nlp.education import detect_education
from app.nlp.taxonomy import load_taxonomy
from app.nlp.titles import clean_title, exact_candidates, norm_tokens, raw_tokens, title_cores
from app.schemas import CheckResult, JobAnalysis, ParsedDocument

_ORDER = {"none": 0, "associate": 1, "bachelor": 2, "master": 3, "doctorate": 4}
_TITLE = "searchability.job_title_match"


_ROLE = "engineer"
PARTIAL_SHARE = 0.6


def _contains(hay: list[str], needle: list[str]) -> bool:
    n = len(needle)
    return n > 0 and any(hay[i : i + n] == needle for i in range(len(hay) - n + 1))


_HEADER_LINES = 10


def _in_line(line: list[str], core: list[str]) -> bool:
    """core tokens appear in order inside one line, at most 2 extra words in between."""
    first = [i for i, t in enumerate(line) if t == core[0]]
    for i in first:
        k = 0
        for j in range(i, min(len(line), i + len(core) + 2)):
            if line[j] == core[k]:
                k += 1
                if k == len(core):
                    return True
    return False


def _scopes(doc: ParsedDocument) -> tuple[list[list[str]], list[list[str]]]:
    """(all lines, role-heading-like lines: header, summary and short title lines), tokenized."""
    lines = [ln.strip() for ln in doc.text.splitlines() if ln.strip()]
    summary = (section_text(doc, "summary") or "").splitlines()
    heads = [
        ln
        for i, ln in enumerate(lines)
        if i < _HEADER_LINES or (len(ln.split()) <= 8 and not ln.endswith("."))
    ] + [ln for ln in summary if ln.strip()]
    return [norm_tokens(ln) for ln in lines], [norm_tokens(ln) for ln in heads]


def job_title_match(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t = "Job title match"
    title = job.job_title
    if not title or not title.strip():
        return make(
            _TITLE,
            t,
            "info",
            "No job title was provided or detected.",
            affects_score=True,
            job_title=None,
            found=False,
            match="none",
        )
    cores = title_cores(title)
    searched = [" ".join(c) for c in cores]
    lines, heads = _scopes(doc)
    flat = [tok for ln in lines for tok in ln]
    raw_lines = [raw_tokens(ln) for ln in doc.text.splitlines() if ln.strip()]
    raw_flat = [tok for ln in raw_lines for tok in ln]
    if any(_contains(raw_flat, c) for c in exact_candidates(title)):
        return make(
            _TITLE,
            t,
            "pass",
            f'The job title "{title}" was found in your resume.',
            affects_score=True,
            job_title=title,
            found=True,
            match="exact",
            searched=searched,
        )
    # Normalized: same role without level, with Developer/Engineer and back-end spellings
    # treated alike.
    if _contains(flat, norm_tokens(clean_title(title))) or any(
        _in_line(ln, c) for c in cores for ln in lines
    ):
        return make(
            _TITLE,
            t,
            "warn",
            f'A close variant of the job title "{title}" was found in your resume.',
            "Use the exact job title from the posting in your summary or headline.",
            affects_score=True,
            job_title=title,
            found=True,
            match="normalized",
            searched=searched,
        )
    # Partial: the domain words are in the resume and a matching role (Engineer/Developer)
    # appears in a heading, the summary or the header.
    bases = set(load_taxonomy().job_titles["base"]) | {_ROLE}
    for core in cores:
        role = next((w for w in reversed(core) if w in bases), None)
        domain = [w for w in core if w != role]
        if role is None:
            partial = all(w in flat for w in core)
        elif domain:
            partial = any(role in ln for ln in heads) and all(w in flat for w in domain)
        else:
            partial = role in flat
        if not partial and len(core) > 1:
            partial = any(sum(w in ln for w in core) / len(core) >= PARTIAL_SHARE for ln in lines)
        if partial:
            return make(
                _TITLE,
                t,
                "warn",
                f'Only part of the job title "{title}" was found in your resume.',
                "Use the exact job title from the posting in your summary or headline.",
                affects_score=True,
                job_title=title,
                found=True,
                match="partial",
                searched=searched,
            )
    return make(
        _TITLE,
        t,
        "fail",
        f'The job title "{title}" was not found in your resume.',
        "Add the exact job title to your summary or headline.",
        affects_score=True,
        job_title=title,
        found=False,
        match="none",
        searched=searched,
    )


def date_formatting(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t, i = "Date formatting", "searchability.date_formatting"
    hits = find_dates(section_or_all(doc, "experience"))
    formats = sorted({h.fmt for h in hits})
    if not hits:
        return make(
            i,
            t,
            "fail",
            "No dates were found in your experience.",
            "Add dates to each role, such as Jan 2020 - Mar 2022.",
            formats=[],
            count=0,
        )
    numeric = any(f.startswith("mm_") for f in formats)
    named = any(f in ("mon_yyyy", "month_yyyy", "mon_yy") for f in formats)
    if all(f in GOOD_FORMATS for f in formats) and not (numeric and named):
        return make(i, t, "pass", "Dates use a standard format.", formats=formats, count=len(hits))
    return make(
        i,
        t,
        "warn",
        "Dates use inconsistent or abbreviated formats.",
        "Use one consistent format such as Jan 2020 or 01/2020 for every date.",
        formats=formats,
        count=len(hits),
    )


_UNIVERSITY_RE = re.compile(r"\b(?:universi\w*|college|institute|polytechnic)\b", re.I)
_ENGINEER_RE = re.compile(r"\b\w+\s+engineer\b|\bengineer\b", re.I)


_SHORT_DEGREES = (
    (re.compile(r"(?<![A-Za-z.])(?:B\.?A\.?|B\.?S\.?)(?=\s+[A-Z])"), "bachelor"),
    (re.compile(r"(?<![A-Za-z.])(?:M\.?A\.?|M\.?S\.?)(?=\s+[A-Z])"), "master"),
)


def _resume_level(text: str, *, in_section: bool = False) -> str:
    best = "none"
    for line in text.splitlines():
        level: str = detect_education(line).required_level
        if (
            level == "none"
            and in_section
            and _UNIVERSITY_RE.search(line)
            and _ENGINEER_RE.search(line)
        ):
            level = "bachelor"  # "Systems Engineer, Some University" in an education section
        if level == "none" and in_section:  # "B.A. Economics": short forms need no "in" here
            level = next((lv for rx, lv in _SHORT_DEGREES if rx.search(line)), "none")
        if _ORDER[level] > _ORDER[best]:
            best = level
    return best


def education_match(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t, i = "Education match", "searchability.education_match"
    req = job.education.required_level
    have = _resume_level(
        section_or_all(doc, "education"), in_section=bool(section_text(doc, "education"))
    )
    d: dict[str, Any] = {"required_level": req, "resume_level": have}
    d["strength"] = job.education.strength
    if req == "none" or job.education.strength != "required":
        return make(
            i,
            t,
            "info",
            "The job description does not list a firm education requirement.",
            affects_score=True,
            **d,
        )
    gap = _ORDER[req] - _ORDER[have] if have != "none" else 2
    if gap <= 0:
        return make(i, t, "pass", "Your education meets the requirement.", affects_score=True, **d)
    rec = f"Make sure your {req} degree requirement is addressed in your education section."
    if gap == 1:
        return make(
            i,
            t,
            "warn",
            "Your education is one level below the requirement.",
            rec,
            affects_score=True,
            **d,
        )
    return make(
        i, t, "fail", "No degree meeting the requirement was found.", rec, affects_score=True, **d
    )
