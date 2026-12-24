"""Helpers for the export tests: a verified draft from a synthetic resume (no real data)."""

import re

from draft_helpers import RESUME, faithful, make_model

from app.parsing import parse_resume
from app.rewrite.enforce import enforce_draft
from app.rewrite.export import export_draft
from app.schemas import ResumeDraft, ResumeModel

PRE_JOB_TEXT = "Backend Engineer. Python, Docker, Kubernetes, SQL, Git."


def verified(text: str = RESUME) -> tuple[ResumeDraft, ResumeModel]:
    model = make_model(text)
    draft = enforce_draft(faithful(model), model, None, complete=True)
    assert not draft.failed
    return draft, model


def export_bytes(fmt: str, page_size: str = "A4", text: str = RESUME) -> bytes:
    draft, model = verified(text)
    return export_draft(draft, model, fmt, "resume-tailored-test", page_size).data  # type: ignore[arg-type]


def tokens(text: str) -> list[str]:
    return sorted(re.findall(r"[A-Za-z0-9+#.%]+", text.lower().replace("|", " ")))


def reparse(fmt: str, data: bytes):  # type: ignore[no-untyped-def]
    return parse_resume(data, f"x.{fmt}", None)
