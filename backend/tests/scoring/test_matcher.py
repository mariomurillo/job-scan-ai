import time

import pytest

from app.nlp import analyze_job
from app.parsing import parse_resume
from app.scoring import compute_match_rate, match_skills
from app.scoring.matcher import credit_for

from .helpers import chk


@pytest.mark.parametrize(
    "jd,cv,t,exp",
    [
        (1, 1, "exact", 1.0),
        (4, 1, "exact", 0.8333),
        (4, 3, "exact", 1.0),
        (2, 5, "exact", 1.0),
        (1, 1, "stem", 0.85),
        (3, 0, "none", 0.0),
    ],
)
def test_credit_table(jd: int, cv: int, t: str, exp: float) -> None:
    assert credit_for(jd, cv, t) == exp


JD = (
    "We need a Python developer with SQL and Docker. Python required. "
    "Strong communication and leadership skills. " * 3
)


def test_match_and_exclude() -> None:
    job = analyze_job(JD)
    resume = parse_resume(None, None, "Senior Python developer with SQL experience. " * 6)
    ms = match_skills(job, resume, {"sql"})
    assert [m.canonical for m in ms] == [s.canonical for s in job.skills]
    by = {m.canonical: m for m in ms}
    assert by["python"].matched and by["python"].match_type == "exact"
    assert by["sql"].excluded and by["sql"].resume_count > 0
    assert not by["docker"].matched and by["docker"].credit == 0.0


def test_full_jd_in_cv_scores_100() -> None:
    job = analyze_job(JD)
    resume = parse_resume(None, None, JD)
    ms = match_skills(job, resume, set())
    rate, band, _ = compute_match_rate(ms, [chk("searchability.job_title_match", "pass")], job)
    assert (rate, band) == (100, "high")


def test_performance() -> None:
    import os

    job = analyze_job(JD * 2)
    resume = parse_resume(None, None, JD)
    job.skills = (job.skills * 20)[:60]
    t = time.perf_counter()
    compute_match_rate(match_skills(job, resume, set()), [], job)
    budget = 0.25 if os.environ.get("CI") else 0.05
    assert time.perf_counter() - t < budget
