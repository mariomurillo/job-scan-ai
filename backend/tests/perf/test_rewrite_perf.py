"""Rewrite budget: generate + estimate under 2 s and export DOCX under 1 s at ~1500 words."""

import statistics
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "rewrite"))
from corpus import jobs, resumes_a  # noqa: E402

from app.nlp import analyze_job, normalize_text  # noqa: E402
from app.parsing import parse_resume  # noqa: E402
from app.rewrite import build_resume_model  # noqa: E402
from app.rewrite.engine import generate_draft  # noqa: E402
from app.rewrite.export import export_draft  # noqa: E402

pytestmark = pytest.mark.perf


def _big() -> str:
    extra = "\n".join(
        f"- Delivered project {n} with Python and SQL for {n % 9 + 2} teams on schedule."
        for n in range(1, 90)
    )
    return resumes_a.SENIOR_SPRING.replace("- Wrote automated tests with pytest.", extra)


def test_generate_and_export_budgets() -> None:
    doc = parse_resume(None, None, _big())
    assert doc.word_count > 1000
    job = analyze_job(normalize_text(jobs.BACKEND_JAVA), None, None)
    gen, exp = [], []
    for _ in range(3):
        t = time.perf_counter()
        model = build_resume_model(doc)
        res = generate_draft(doc, model, job)
        gen.append(time.perf_counter() - t)
        assert res.ok and res.draft is not None
        t = time.perf_counter()
        export_draft(res.draft, model, "docx", "x")
        exp.append(time.perf_counter() - t)
    assert statistics.median(gen) < 2.0 and statistics.median(exp) < 1.0


def test_report_items_budget() -> None:
    """Plan 17d: building the items (real checks re-run on both texts) adds <= 150 ms."""
    from app.checks import run_checks
    from app.rewrite.render import render_text
    from app.rewrite.report_items import build_report_items

    doc = parse_resume(None, None, _big())
    job = analyze_job(normalize_text(jobs.BACKEND_JAVA), None, None)
    model = build_resume_model(doc)
    res = generate_draft(doc, model, job)
    assert res.draft is not None
    checks = run_checks(doc, job)
    for c in checks:
        c.status = "warn"
    acc = render_text(res.draft, model, job, accepted_only=True)
    times = []
    for _ in range(3):
        t = time.perf_counter()
        build_report_items(
            checks, res.draft, res.length, res.pages, None, acc,
            lambda: render_text(res.draft, model, job, accepted_only=False), job,
        )  # fmt: skip
        times.append(time.perf_counter() - t)
    assert statistics.median(times) < 0.15
