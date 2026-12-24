"""Detection of seniority level and minimum years of experience."""

import re

from app.schemas.job import SeniorityReq

_YEARS_RE = re.compile(r"(\d{1,2})\s*\+?\s*(?:(?:-|to)\s*\d{1,2}\s*\+?\s*)?(?:years?|yrs?)\b", re.I)
_TITLE_LEVELS: list[tuple[str, re.Pattern[str]]] = [
    ("intern", re.compile(r"\b(?:intern|internship|trainee)\b", re.I)),
    ("junior", re.compile(r"\b(?:junior|jr\.?|entry)\b", re.I)),
    ("senior", re.compile(r"\b(?:senior|sr\.?)(?![A-Za-z])", re.I)),
    ("lead", re.compile(r"\b(?:lead|principal|staff)\b", re.I)),
    ("manager", re.compile(r"\b(?:manager|head)\b", re.I)),
    ("director", re.compile(r"\bdirector\b", re.I)),
    ("executive", re.compile(r"\b(?:vp|vice president|chief|c[eto]o)\b", re.I)),
]


def _level_from_years(years: int) -> str:
    if years <= 1:
        return "junior"
    if years <= 4:
        return "mid"
    if years <= 7:
        return "senior"
    return "lead"


def detect_seniority(text: str, job_title: str | None) -> SeniorityReq:
    min_years: int | None = None
    evidence: str | None = None
    for m in _YEARS_RE.finditer(text):
        n = int(m.group(1))
        if 1 <= n <= 30 and (min_years is None or n < min_years):
            min_years = n
            lo = max(text.rfind("\n", 0, m.start()) + 1, m.start() - 20)
            hi = text.find("\n", m.end())
            hi = min(hi if hi >= 0 else len(text), m.end() + 40)
            evidence = text[lo:hi].strip().lstrip("- ").strip()
    level: str = "unknown"
    if job_title:
        for name, pat in _TITLE_LEVELS:
            if pat.search(job_title):
                level = name
                break
    if level == "unknown" and min_years is not None:
        level = _level_from_years(min_years)
    return SeniorityReq(
        level=level,
        min_years=min_years,
        evidence=evidence,
    )
