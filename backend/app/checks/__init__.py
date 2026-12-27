"""ATS checks: searchability, recruiter tips and formatting (plan 06)."""

import logging

from app.checks.base import CheckFn, make
from app.checks.formatting import FORMATTING
from app.checks.recruiter import RECRUITER
from app.checks.searchability import SEARCHABILITY
from app.schemas import CheckResult, JobAnalysis, ParsedDocument

logger = logging.getLogger(__name__)

REGISTRY: list[CheckFn] = [*SEARCHABILITY, *RECRUITER, *FORMATTING]

_TITLES = {
    "contact_email": "Email address",
    "contact_phone": "Phone number",
    "contact_address": "Address",
    "summary": "Professional summary",
    "section_headings": "Section headings",
    "job_title_match": "Job title match",
    "date_formatting": "Date formatting",
    "education_match": "Education match",
    "file_type": "File type",
    "measurable_results": "Measurable results",
    "word_count": "Word count",
    "resume_tone": "Resume tone",
    "web_presence": "Web presence",
    "job_level_match": "Job level match",
    "fonts": "Fonts",
    "font_size": "Font size",
    "tables": "Tables",
    "columns": "Columns",
    "images": "Images",
    "header_footer": "Header and footer",
    "page_count": "Page count",
}
_GROUP: dict[str, list[CheckFn]] = {
    "searchability": SEARCHABILITY,
    "recruiter": RECRUITER,
    "formatting": FORMATTING,
}


def run_checks(resume: ParsedDocument, job: JobAnalysis) -> list[CheckResult]:
    results: list[CheckResult] = []
    for group, fns in _GROUP.items():
        if group == "formatting" and resume.layout is None:
            continue
        for fn in fns:
            try:
                results.append(fn(resume, job))
            except Exception:  # a failing check must never break the scan
                logger.warning("event=check_failed operation=scan stage=checks outcome=fallback")
                results.append(
                    make(
                        f"{group}.{fn.__name__}",
                        _TITLES[fn.__name__],
                        "info",
                        "Check could not be evaluated.",
                    )
                )
    return results
