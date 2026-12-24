"""Helpers for the plan 17f verifier tests (synthetic data only)."""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from length_helpers import long_resume  # noqa: E402
from loc_helpers import lin  # noqa: E402

from app.nlp import analyze_job, normalize_text  # noqa: E402
from app.parsing import parse_resume  # noqa: E402
from app.rewrite import build_resume_model  # noqa: E402
from app.rewrite.enforce import enforce_draft  # noqa: E402
from app.rewrite.engine import generate_draft  # noqa: E402
from app.rewrite.user_location import validate_location  # noqa: E402
from app.schemas import ResumeDraft  # noqa: E402

JD = (
    "Senior Backend Engineer\nWe are hiring a senior backend engineer for our platform team. "
    "Requirements: Java, SQL, Docker, Kubernetes, Python and Git. Terraform and AWS are a plus."
)


def long_no_address(entries: int = 6, per: int = 9) -> str:
    """No address anywhere (5-digit numbers would be read as a ZIP, so they are shortened)."""
    t = long_resume(entries, per).replace(" | Austin, TX", "")
    return re.sub(r"\b\d{5,}\b", "412", t)


def prepare(text: str | None = None):  # type: ignore[no-untyped-def]
    doc = parse_resume(None, None, text or long_no_address())
    model = build_resume_model(doc)
    job = analyze_job(normalize_text(JD), "Senior Backend Engineer", None)
    return doc, model, job


def make_loc(doc, city: str = "Austin", region: str = "TX"):  # type: ignore[no-untyped-def]
    return validate_location(lin(city, region), doc, "2026-01-01T00:00:00Z")


def generate(text: str | None = None, location: bool = True):  # type: ignore[no-untyped-def]
    doc, model, job = prepare(text)
    loc = make_loc(doc) if location else None
    res = generate_draft(doc, model, job, user_location=loc)
    assert res.ok and res.draft is not None, res.refusal
    return doc, model, job, loc, res


def accept_all(d: ResumeDraft) -> ResumeDraft:
    w = d.model_copy(deep=True)
    for c in w.changes:
        c.decision = "accepted"
    for i in w.items:
        if i.decision == "pending":
            i.decision = "accepted"
    return w


def verify(d, model, job, loc):  # type: ignore[no-untyped-def]
    return enforce_draft(d, model, job, complete=True, user_location=loc)
