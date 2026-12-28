"""Plan 19d: sidebar PDFs, DOCX/PDF bullet loss and `(cid:N)` bullets (synthetic data only)."""

import pytest
from promote_corpus_helpers import POSITIVES, b, model_of

from app.parsing import parse_resume
from app.rewrite import build_resume_model
from app.rewrite.promote import find_promotions

UPPER = next(p for p in POSITIVES if p.id == "P_ADDL_UPPER").text


@pytest.mark.parametrize("side", ["right", "left"])
def test_sidebar_uncertain_order_promotes_nothing_else_requires_title(side: str) -> None:
    doc = parse_resume(b.pdf_sidebar(UPPER, side), "cv.pdf", None)
    m = build_resume_model(doc)
    if "column_order_uncertain" in doc.warnings:
        assert not any(e.promoted for e in m.experience)
        assert find_promotions(doc).zones == ()
    else:
        # multi-column without uncertainty: a job with a title word may be promoted
        assert all(e.id[0] in "ep" for e in m.experience)


def test_cid_bullets_count_as_bullets() -> None:
    text = UPPER.replace("- Led the platform", "(cid:127) Led the platform").replace(
        "- Shipped the", "(cid:127) Shipped the"
    )
    doc, m = model_of("txt", text)
    assert [e.id for e in m.experience if e.promoted] == ["p1"]


def test_docx_list_bullet_style_promotes() -> None:
    doc, m = model_of("docx", UPPER)
    assert "- Led the platform" in doc.text  # List Bullet markers preserved by extract_docx
    assert [e.id for e in m.experience if e.promoted] == ["p1"]


def test_unmarked_prose_in_plain_text_is_not_a_bullet() -> None:
    text = UPPER.replace("- Led the", "Led the").replace("- Shipped the", "Shipped the")
    _, m = model_of("txt", text)
    assert not any(e.promoted for e in m.experience)
