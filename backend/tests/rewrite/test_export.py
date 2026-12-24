"""Export unit tests (plan 16e2): DOCX XML rules, page size, TXT/MD, PDF edge cases."""

import io
import re
import sys
import zipfile

import docx
import pytest
from draft_helpers import RESUME
from export_helpers import export_bytes, verified

from app.errors import AppError
from app.rewrite.export import export_draft, safe_name
from app.rewrite.export.pdf import pdf_available


def _xml(data: bytes) -> str:
    z = zipfile.ZipFile(io.BytesIO(data))
    return "".join(z.read(n).decode() for n in z.namelist() if n.endswith(".xml"))


def test_docx_has_no_forbidden_elements() -> None:
    xml = _xml(export_bytes("docx"))
    for tag in ("<w:tbl>", "w:txbxContent", "w:drawing", "w:vanish", "w:pict", "w:ins ", "w:del "):
        assert tag not in xml
    doc_xml = zipfile.ZipFile(io.BytesIO(export_bytes("docx"))).read("word/document.xml").decode()
    d = docx.Document(io.BytesIO(export_bytes("docx")))
    used = "".join(d.styles[n].element.xml for n in ("Normal", "Title", "Heading 1", "List Bullet"))
    for part in (doc_xml, used):
        colors = {c.upper() for c in re.findall(r'w:color w:val="([0-9A-Fa-f]{6}|auto)"', part)}
        assert colors <= {"000000", "AUTO"}
        assert "themeColor" not in part
    assert "w:headerReference" not in doc_xml and "w:footerReference" not in doc_xml
    assert "w:tab/" not in doc_xml


def test_docx_styles_and_properties() -> None:
    d = docx.Document(io.BytesIO(export_bytes("docx")))
    styles = {p.style.name for p in d.paragraphs}
    assert {"Title", "Heading 1", "List Bullet"} <= styles
    assert len(d.tables) == 0 and not d.inline_shapes
    assert d.core_properties.author == "" and d.core_properties.title == ""
    assert d.styles["Normal"].font.name == "Calibri"


@pytest.mark.parametrize(("size", "w", "h"), [("A4", 210, 297), ("LETTER", 215.9, 279.4)])
def test_docx_page_size(size: str, w: float, h: float) -> None:
    sec = docx.Document(io.BytesIO(export_bytes("docx", size))).sections[0]
    assert sec.page_width.mm == pytest.approx(w, abs=0.2)  # type: ignore[union-attr]
    assert sec.page_height.mm == pytest.approx(h, abs=0.2)  # type: ignore[union-attr]


@pytest.mark.skipif(not pdf_available(), reason="reportlab not installed")
@pytest.mark.parametrize(("size", "w"), [("A4", 595), ("LETTER", 612)])
def test_pdf_page_size(size: str, w: int) -> None:
    import pdfplumber

    with pdfplumber.open(io.BytesIO(export_bytes("pdf", size))) as pdf:
        assert round(float(pdf.pages[0].width)) == pytest.approx(w, abs=1)


def test_txt_and_markdown_content() -> None:
    txt = export_bytes("txt").decode()
    md = export_bytes("md").decode()
    assert txt.startswith("Alex Sample\n") and "- Wrote automated tests with pytest." in txt
    assert md.startswith("# Alex Sample") and "## EXPERIENCE" in md
    assert txt.index("Orbit Systems") < txt.index("Lumen Works")  # order is kept
    for forbidden in ("AI wording", "Implied", "Added by you"):
        assert forbidden not in txt and forbidden not in md


def test_missing_summary_and_unknown_entry_still_export() -> None:
    text = "Pat Example\npat@example.com\n\nEXPERIENCE\nDeveloper\n- Wrote Python scripts.\n"
    text += "- Fixed many bugs in the billing code and wrote tests for each fix. " * 6
    out = export_bytes("txt", text=text).decode()
    assert "Developer" in out and "- Wrote Python scripts." in out


def test_pdf_rejects_non_latin_text() -> None:
    draft, model = verified(RESUME.replace("Alex Sample", "Alex Sample \u4e2d"))
    if not pdf_available():
        pytest.skip("reportlab not installed")
    with pytest.raises(AppError) as exc:
        export_draft(draft, model, "pdf", "x")
    assert exc.value.code == "pdf_charset_unsupported"


def test_pdf_without_reportlab_is_501(monkeypatch: pytest.MonkeyPatch) -> None:
    for mod in [m for m in sys.modules if m.startswith("reportlab")]:
        monkeypatch.delitem(sys.modules, mod)
    monkeypatch.setitem(sys.modules, "reportlab", None)
    draft, model = verified()
    with pytest.raises(AppError) as exc:
        export_draft(draft, model, "pdf", "x")
    assert exc.value.status == 501 and exc.value.code == "pdf_unavailable"
    assert export_draft(draft, model, "txt", "x").data  # other formats keep working


def test_safe_name_has_no_traversal_or_spaces() -> None:
    assert safe_name("../../etc/my resume", "docx") == "etc-my-resume.docx"
    assert safe_name("///", "pdf") == "resume-tailored.pdf"
    assert len(safe_name("a" * 200, "md")) <= 83
