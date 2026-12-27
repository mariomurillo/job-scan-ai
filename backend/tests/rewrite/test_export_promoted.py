"""Plan 19c: export round trip with promoted entries (synthetic data only)."""

import pytest
from engine_helpers import JD_JAVA, run
from export_helpers import reparse
from test_engine_promoted import cv

from app.rewrite import build_resume_model
from app.rewrite.enforce import enforce_draft
from app.rewrite.export import export_draft
from app.rewrite.export.pdf import pdf_available
from app.rewrite.render import render_text

FORMATS = ["docx", "txt", *(["pdf"] if pdf_available() else [])]


def exported(fmt: str, text: str):  # type: ignore[no-untyped-def]
    doc, model, job, res = run(text, JD_JAVA)
    assert res.ok and res.draft is not None
    draft = enforce_draft(res.draft, model, job, complete=True)
    assert not draft.failed
    return model, export_draft(draft, model, fmt, "resume-tailored-test", "A4").data  # type: ignore[arg-type]


def reload(fmt: str, data: bytes):  # type: ignore[no-untyped-def]
    if fmt == "txt":
        from app.parsing import parse_resume

        return parse_resume(None, None, data.decode("utf-8"))
    return reparse(fmt, data)


def exp_entries(doc):  # type: ignore[no-untyped-def]
    return build_resume_model(doc).experience


@pytest.mark.parametrize("fmt", FORMATS)
def test_pure_job_zone_roundtrip_no_double_experience(fmt: str) -> None:
    model, data = exported(fmt, cv(per=4, mixed=False))
    doc = reload(fmt, data)
    kinds = [s.kind for s in doc.sections]
    assert kinds.count("experience") == 1
    assert len(exp_entries(doc)) == len(model.experience) == 4
    assert doc.text.count("Globex Inc") == 1
    assert doc.text.count("Jan 2022") == 1
    assert doc.text.index("Globex Inc") < doc.text.index("Company 1 Systems")


@pytest.mark.parametrize("fmt", FORMATS)
def test_mixed_zone_roundtrip_keeps_entries_and_order(fmt: str) -> None:
    model, data = exported(fmt, cv(per=2, mixed=True))
    doc = reload(fmt, data)
    kinds = [s.kind for s in doc.sections]
    assert kinds.count("experience") == 1
    assert len(exp_entries(doc)) == 4
    assert doc.text.count("Globex Inc") == 1
    assert (
        doc.text.index("Globex Inc")
        < doc.text.index("Company 1 Systems")
        < doc.text.index("Company 3 Systems")
    )
    assert doc.text.count("Additional Information") == 1


def test_render_text_keeps_document_position() -> None:
    doc, model, job, res = run(cv(per=4), JD_JAVA)
    out = render_text(res.draft, model, job, accepted_only=False)
    assert out.index("Globex Inc") < out.index("Company 1 Systems") < out.index("Company 3 Systems")
