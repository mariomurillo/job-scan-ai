import statistics
import time

import golden_support as g
import pytest

from app.nlp import analyze_job, normalize_text
from app.scoring import compute_match_rate, match_skills

pytestmark = pytest.mark.perf


def test_pipeline_median_under_2s() -> None:
    times = []
    for _ in range(5):
        t = time.perf_counter()
        g.run_case("pdf_two_columns_table")
        times.append(time.perf_counter() - t)
    assert statistics.median(times) < 2.0


def test_scoring_median_under_300ms() -> None:
    from app.checks import run_checks

    resume = g.load_resume("pdf_two_columns_table")
    text = normalize_text(g.job_text("pdf_two_columns_table"))
    checks = run_checks(resume, analyze_job(text))
    times = []
    for _ in range(5):
        t = time.perf_counter()
        job = analyze_job(text)
        skills = match_skills(job, resume, set())
        compute_match_rate(skills, checks, job)
        times.append(time.perf_counter() - t)
    assert statistics.median(times) < 0.3
