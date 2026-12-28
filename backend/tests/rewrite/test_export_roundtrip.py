"""Round trip (plan 16e2): exported files pass our own parser and formatting checks."""

import pytest
from draft_helpers import RESUME, job
from export_helpers import export_bytes, reparse, tokens, verified

from app.checks import run_checks
from app.parsing import parse_resume
from app.rewrite.check_structure import CANONICAL_SECTION_ORDER
from app.rewrite.export import export_draft
from app.rewrite.export.pdf import pdf_available
from app.rewrite.render import render_text

FORMATS = ["docx", *(["pdf"] if pdf_available() else [])]


@pytest.mark.parametrize("fmt", FORMATS)
def test_layout_flags_and_sections(fmt: str) -> None:
    doc = reparse(fmt, export_bytes(fmt))
    lay = doc.layout
    assert lay is not None
    assert (lay.column_count, lay.table_count, lay.image_count) == (1, 0, 0)
    assert not lay.has_text_boxes and not lay.contact_in_header_footer
    src_kinds = {s.kind for s in parse_resume(None, None, RESUME).sections}
    expected_kinds = [k for k in CANONICAL_SECTION_ORDER if k in src_kinds]
    assert [s.kind for s in doc.sections] == expected_kinds
    hop2_draft, hop2_model = verified(doc.text)
    hop2_doc = reparse(fmt, export_draft(hop2_draft, hop2_model, fmt, "hop2").data)  # type: ignore[arg-type]
    assert [s.kind for s in hop2_doc.sections] == expected_kinds
    assert doc.contact.emails and doc.contact.phones


@pytest.mark.parametrize("fmt", FORMATS)
def test_formatting_and_searchability_checks_pass(fmt: str) -> None:
    doc = reparse(fmt, export_bytes(fmt))
    res = {r.id: r for r in run_checks(doc, job("python", "docker"))}
    formatting = [r for r in res.values() if r.group == "formatting"]
    assert formatting
    bad = [r.id for r in formatting if r.status != "pass" and r.id != "formatting.page_count"]
    assert bad == []
    for rid, r in res.items():
        if rid.startswith(("searchability.contact_", "searchability.section_headings")):
            assert r.status == "pass", (rid, r.message)
    # mixed date formats come from the source resume, so only a hard fail is a bug
    assert res["searchability.date_formatting"].status != "fail"


def test_docx_text_equals_rendered_text_tokens() -> None:
    draft, model = verified()
    doc = reparse("docx", export_bytes("docx"))
    assert tokens(doc.text) == tokens(render_text(draft, model))


@pytest.mark.skipif(not pdf_available(), reason="reportlab not installed")
def test_pdf_text_equals_rendered_text_tokens() -> None:
    draft, model = verified()
    doc = reparse("pdf", export_bytes("pdf"))
    assert tokens(doc.text) == tokens(render_text(draft, model))


@pytest.mark.parametrize("fmt", [*FORMATS, "txt", "md"])
def test_nothing_invented(fmt: str) -> None:
    src = set(tokens(RESUME))
    data = export_bytes(fmt)
    text = data.decode() if fmt in ("txt", "md") else reparse(fmt, data).text
    extra = set(tokens(text)) - src - {"-", "#", "##"}
    assert extra == set()
