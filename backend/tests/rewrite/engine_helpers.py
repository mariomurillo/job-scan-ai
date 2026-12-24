"""Helpers for the engine tests: synthetic resumes and jobs only."""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from draft_helpers import RESUME  # noqa: E402

from app.nlp import analyze_job, normalize_text  # noqa: E402
from app.parsing import parse_resume  # noqa: E402
from app.rewrite import build_resume_model  # noqa: E402
from app.rewrite.engine import generate_draft  # noqa: E402
from app.rewrite.render import render_text  # noqa: E402
from app.rewrite.types import RewriteOptions, RewriteResult  # noqa: E402

JD_JAVA = (
    "Senior Backend Engineer\nWe are hiring a senior backend engineer for our platform team. "
    "Requirements: Java, SQL, Docker, Kubernetes, Python and Git. Terraform and AWS are a plus. "
    "You will build services with Spring Boot and work with product managers."
)
JD_NONE = (
    "Marketing Manager\nWe are hiring a marketing manager for our growing brand team. "
    "Requirements: SEO, Photoshop, Salesforce, copywriting and Hootsuite experience. "
    "You will plan campaigns, manage budgets and report results to leadership each month."
)
JD_SHORT = (
    "Senior Backend Engineer\nWe are hiring a backend engineer for our platform team. "
    "Requirements: Python and SQL experience. You will build and maintain services "
    "used by many customers and work closely with product managers."
)


def run(
    text: str,
    jd: str,
    opts: RewriteOptions | None = None,
    title: str | None = "Senior Backend Engineer",
):  # type: ignore[no-untyped-def]
    doc = parse_resume(None, None, text)
    model = build_resume_model(doc)
    job = analyze_job(normalize_text(jd), title, None)
    return doc, model, job, generate_draft(doc, model, job, opts)


def rendered(res: RewriteResult, doc, model, job) -> str:  # type: ignore[no-untyped-def]
    assert res.draft is not None
    return render_text(res.draft, model, job, accepted_only=False)


def tokens(text: str) -> set[str]:
    return {t.lower().strip(".") for t in re.findall(r"[A-Za-z0-9+#.%]+", text)} - {""}


__all__ = ["JD_JAVA", "JD_SHORT", "JD_NONE", "RESUME", "rendered", "run", "tokens"]
