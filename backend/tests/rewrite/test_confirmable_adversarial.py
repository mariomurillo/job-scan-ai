"""Plan 18b R1: AI-chosen text that could be printed in the CV must not look like a claim."""

import pytest
from ai_job_helpers import JD_AI

from app.llm.base import ExtractedSkill
from app.llm.merge import merge_llm_skills
from app.nlp import analyze_job, normalize_text
from app.rewrite.confirmable import safe_display
from app.schemas.job import JobSkill

BAD = [
    "10 years experience", "5+ years", "Senior level", "MBA preferred", "Bachelor's degree",
    "Acme Corp", "Backend Engineer", "Python 3.12", "Java 17", "v2 API", "team of 12",
    "jane@example.com", "www.example.com", "Jan 2020", "2019-2023", "proven leader", "strong",
    "the and of", "Cloud\u200bOps", "Pyth\u043en tooling", "AWS\nGCP", "x" * 41, "(AWS)",
    "AWS, GCP", "Redis @ scale", "100% uptime", "$5 tooling", "Key: value", "-dash", "a",
    "one two three four five six", "tab\tsep", "Acme Corp tooling", "visa sponsorship",
    "\u202eevil", "Spring 2.0",
]  # fmt: skip
GOOD = ["k8s", "S3 buckets", "CI/CD pipelines", "C#", "Node.js tooling", "oauth2", "R&D tooling"]


def _skill(display: str) -> tuple[JobSkill, object]:
    jd = f"{JD_AI} Also: {display}. {display}"
    job = analyze_job(normalize_text(jd), "Backend Engineer", "Acme Corp")
    job = merge_llm_skills(job, [ExtractedSkill(name=display, category="hard")])
    found = next((s for s in job.skills if s.canonical == display.strip().lower()), None)
    if found is None:  # the merge itself already refused it
        found = JobSkill(canonical=display.lower(), display=display, category="hard",
                         jd_count=1, jd_spans=[], importance=0.5)  # fmt: skip
    return found, job


@pytest.mark.parametrize("display", BAD)
def test_adversarial_display_is_not_printable(display: str) -> None:
    skill, job = _skill(display)
    assert not safe_display(skill, job)  # type: ignore[arg-type]


@pytest.mark.parametrize("display", GOOD)
def test_glued_and_plain_names_pass(display: str) -> None:
    skill, job = _skill(display)
    assert skill.display == display and safe_display(skill, job)  # type: ignore[arg-type]


def test_never_raises() -> None:
    job = analyze_job(normalize_text(JD_AI), None, None)
    bad = JobSkill(canonical="x", display="\ud800 broken", category="hard",
                   jd_count=1, importance=0.5)  # fmt: skip
    assert safe_display(bad, job) is False
