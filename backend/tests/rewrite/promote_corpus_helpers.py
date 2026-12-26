"""Helpers for the plan 19d corpus tests (synthetic data only)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from corpus import builders as b  # noqa: E402
from corpus.resumes_promoted import POSITIVES  # noqa: E402
from corpus.resumes_promoted_neg import NEGATIVES  # noqa: E402
from engine_helpers import JD_JAVA  # noqa: E402

from app.nlp import analyze_job, normalize_text  # noqa: E402
from app.parsing import parse_resume  # noqa: E402
from app.rewrite import build_resume_model  # noqa: E402
from app.rewrite.engine import generate_draft  # noqa: E402
from app.schemas import ParsedDocument, ResumeModel  # noqa: E402

FORMATS = ["txt", "docx", "pdf"]
JOB = analyze_job(normalize_text(JD_JAVA), None, None)


def parse(fmt: str, text: str) -> ParsedDocument:
    if fmt == "txt":
        return parse_resume(None, None, text)
    if fmt == "docx":
        return parse_resume(b.docx_plain(text), "x.docx", None)
    return parse_resume(b.pdf_single(text), "x.pdf", None)


def model_of(fmt: str, text: str) -> tuple[ParsedDocument, ResumeModel]:
    doc = parse(fmt, text)
    return doc, build_resume_model(doc)


def span_text(m: ResumeModel, e, field: str) -> str:  # type: ignore[no-untyped-def]
    sid = getattr(e, field)
    return m.spans[sid].text if sid else ""


def header_blob(m: ResumeModel, e) -> str:  # type: ignore[no-untyped-def]
    ids = [e.title, e.company, e.dates, *e.other]
    return " | ".join(m.spans[i].text for i in ids if i)


def draft_of(doc: ParsedDocument, m: ResumeModel):  # type: ignore[no-untyped-def]
    res = generate_draft(doc, m, JOB)
    assert res.ok and res.draft is not None
    return res.draft


__all__ = [
    "FORMATS",
    "JOB",
    "NEGATIVES",
    "POSITIVES",
    "b",
    "draft_of",
    "header_blob",
    "model_of",
    "parse",
]
