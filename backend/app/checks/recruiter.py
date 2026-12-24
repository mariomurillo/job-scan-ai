"""Recruiter tips: informative checks that do not affect the match rate."""

import re
from typing import Any

from app.checks.base import CheckFn, load_list, make, section_or_all
from app.checks.dates import find_dates, total_years
from app.nlp.tokenize import tokenize
from app.schemas import CheckResult, JobAnalysis, ParsedDocument

# Over-qualified: total experience at least 2x the requested years AND at least 6 years more.
OVERQUALIFIED_FACTOR = 2
OVERQUALIFIED_MARGIN = 6
_PCT = re.compile(r"\d+(?:\.\d+)?\s?%")
_MONEY = re.compile(r"[$\u20ac\u00a3]\s?\d|\b\d+(?:\.\d+)?\s?(?:k|m|bn|million|billion)\b", re.I)
_PHONE = re.compile(r"\+?\(?\d[\d\s().-]{7,}\d")
_YEAR = re.compile(r"\b(?:19[5-9]\d|20\d{2})\b")
_NOUNS = {
    "users",
    "customers",
    "clients",
    "people",
    "engineers",
    "projects",
    "hours",
    "days",
    "weeks",
    "team",
    "members",
    "countries",
    "stores",
    "accounts",
    "tickets",
    "requests",
    "x",
}


def _strip(line: str) -> str:
    for h in reversed(find_dates(line)):
        line = line[: h.start] + " " + line[h.end :]
    line = _PHONE.sub(
        lambda m: " " if sum(c.isdigit() for c in m.group(0)) >= 9 else m.group(0), line
    )
    return _YEAR.sub(" ", line)


def _has_result(line: str) -> bool:
    s = _strip(line)
    if _PCT.search(s) or _MONEY.search(s):
        return True
    toks = [t.lower for t in tokenize(s)]
    for i, tok in enumerate(toks):
        if (
            tok.replace(".", "", 1).isdigit()
            and float(tok) >= 2
            and _NOUNS & set(toks[i + 1 : i + 4])
        ):
            return True
    return False


def measurable_results(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t, i = "Measurable results", "recruiter.measurable_results"
    text = section_or_all(doc, "experience", "projects")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    hits = [ln for ln in lines if _has_result(ln)]
    d: dict[str, Any] = {"count": len(hits), "examples": hits[:5]}
    if len(hits) >= 5:
        return make(i, t, "pass", "Your resume includes measurable results.", **d)
    rec = "Add numbers, percentages or amounts that show the impact of your work."
    if hits:
        return make(i, t, "warn", "Your resume includes few measurable results.", rec, **d)
    return make(i, t, "fail", "No measurable results were found.", rec, **d)


def word_count(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t, i = "Word count", "recruiter.word_count"
    n = doc.word_count
    d: dict[str, Any] = {"word_count": n, "page_count": doc.page_count}
    if 400 <= n <= 1000:
        return make(i, t, "pass", "The resume length is appropriate.", **d)
    rec = "Aim for 400 to 1,000 words."
    if 250 <= n <= 1300:
        return make(
            i, t, "warn", "The resume length is slightly outside the ideal range.", rec, **d
        )
    return make(i, t, "fail", "The resume length is far outside the ideal range.", rec, **d)


def resume_tone(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t, i = "Resume tone", "recruiter.resume_tone"
    low = doc.text.lower()
    found: list[dict[str, Any]] = []
    for phrase in load_list("negative_words"):
        n = len(re.findall(rf"(?<![a-z]){re.escape(phrase)}(?![a-z])", low))
        if n:
            found.append({"phrase": phrase, "count": n})
    found.sort(key=lambda f: (-int(f["count"]), str(f["phrase"])))
    total = len(found)
    if total == 0:
        return make(i, t, "pass", "No overused buzzwords were found.", found=found)
    rec = "Replace buzzwords with concrete achievements."
    if total <= 3:
        return make(i, t, "warn", "A few overused buzzwords were found.", rec, found=found)
    return make(i, t, "fail", "Many overused buzzwords were found.", rec, found=found)


def web_presence(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t, i = "Web presence", "recruiter.web_presence"
    urls = doc.contact.urls
    if doc.contact.linkedin_url:
        return make(i, t, "pass", "A LinkedIn profile link was found.", urls=urls)
    if urls:
        return make(
            i,
            t,
            "warn",
            "A web link was found, but not a LinkedIn profile.",
            "Add your LinkedIn profile URL.",
            urls=urls,
        )
    return make(
        i, t, "fail", "No profile links were found.", "Add your LinkedIn profile URL.", urls=urls
    )


def job_level_match(doc: ParsedDocument, job: JobAnalysis) -> CheckResult:
    t, i = "Job level match", "recruiter.job_level_match"
    need = job.seniority.min_years
    years = total_years(section_or_all(doc, "experience"))
    d: dict[str, Any] = {
        "required_years": need,
        "resume_years": years,
        "level": job.seniority.level,
    }
    if need is None:
        return make(
            i, t, "info", "No specific years of experience were found in this job description.", **d
        )
    if years is not None and years >= need:
        if years >= need * OVERQUALIFIED_FACTOR and years >= need + OVERQUALIFIED_MARGIN:
            return make(
                i,
                t,
                "warn",
                f"You have more years of experience ({years:g}) than the role requires "
                f"({need}+). This check compares your total experience, not only the "
                "most relevant roles.",
                "Make sure your summary and recent roles show why this level fits, or "
                "focus on the experience most relevant to this role.",
                overqualified=True,
                **d,
            )
        return make(i, t, "pass", "Your experience meets the requested years.", **d)
    return make(
        i,
        t,
        "warn",
        "Your experience may be below the requested years.",
        "Make your employment dates clear and highlight the most relevant experience.",
        **d,
    )


RECRUITER: list[CheckFn] = [
    measurable_results,
    word_count,
    resume_tone,
    web_presence,
    job_level_match,
]
