import time

import make_fixtures as mf
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.errors import ParseError
from app.parsing import parse_resume
from app.parsing.clean import clean_text
from app.parsing.contact import _phones, extract_contact
from app.parsing.detect import sniff_type
from app.parsing.sections import split_sections
from app.schemas import ParsedDocument

PAD = " Managed reporting and analytics projects for several teams worldwide." * 4


def covers(doc: ParsedDocument) -> bool:
    secs = doc.sections
    return (
        bool(secs)
        and secs[0].start == 0
        and secs[-1].end == len(doc.text)
        and all(a.end == b.start for a, b in zip(secs, secs[1:], strict=False))
    )


def test_simple_pdf() -> None:
    doc = parse_resume(mf.simple_pdf(), "simple.pdf", None)
    ParsedDocument.model_validate(doc.model_dump())
    assert doc.source_type == "pdf" and doc.layout is not None
    assert doc.layout.column_count == 1
    kinds = {s.kind for s in doc.sections}
    assert {"summary", "experience", "education", "skills"} <= kinds
    assert doc.contact.emails == ["jane@example.com"]
    assert doc.contact.phones == ["(555) 010-2030"]
    assert doc.contact.has_address
    assert covers(doc)
    assert doc.layout.fonts[0].name.startswith("Helvetica")


def test_two_column_pdf() -> None:
    doc = parse_resume(mf.two_column_pdf(), "t.pdf", None)
    assert doc.layout is not None and doc.layout.column_count == 2
    assert doc.text.index("LEFT_MARKER_END") < doc.text.index("RIGHT_MARKER_START")


def test_table_pdf() -> None:
    doc = parse_resume(mf.table_pdf(), "t.pdf", None)
    assert doc.layout is not None and doc.layout.table_count >= 1


def test_pdf_errors() -> None:
    with pytest.raises(ParseError) as e:
        parse_resume(mf.image_only_pdf(), "a.pdf", None)
    assert e.value.code == "scanned_pdf"
    with pytest.raises(ParseError) as e:
        parse_resume(mf.encrypted_pdf(), "a.pdf", None)
    assert e.value.code == "encrypted_pdf"
    with pytest.raises(ParseError) as e:
        parse_resume(mf.corrupt_pdf(), "a.pdf", None)
    assert e.value.code == "corrupt_file"


def test_type_and_size_errors() -> None:
    with pytest.raises(ParseError) as e:
        parse_resume(b"hello world", "a.txt", None)
    assert e.value.code == "unsupported_type"
    with pytest.raises(ParseError) as e:
        parse_resume(b"%PDF-" + b"0" * (6 * 1024 * 1024), "a.pdf", None)
    assert e.value.code == "file_too_large"
    with pytest.raises(ParseError) as e:
        sniff_type(b"PK\x03\x04junk")
    assert e.value.code == "corrupt_file"


def test_table_docx() -> None:
    doc = parse_resume(mf.table_docx(), "t.docx", None)
    assert doc.layout is not None and doc.layout.table_count >= 1
    assert "Python | SQL" in doc.text
    assert covers(doc)


def test_image_docx() -> None:
    doc = parse_resume(mf.image_docx(), "i.docx", None)
    assert doc.layout is not None and doc.layout.image_count == 1


def test_header_contact_docx() -> None:
    doc = parse_resume(mf.header_contact_docx(), "h.docx", None)
    assert "header_person@example.com" in doc.contact.emails
    assert doc.layout is not None
    assert doc.layout.contact_in_header_footer is True
    assert doc.layout.has_header_footer_text is True


def test_textbox_docx() -> None:
    doc = parse_resume(mf.textbox_docx(), "x.docx", None)
    assert doc.layout is not None and doc.layout.has_text_boxes is True
    assert "text_in_text_boxes" in doc.warnings
    assert "TEXTBOX_CONTENT" in doc.text


def test_fonts_docx() -> None:
    doc = parse_resume(mf.fonts_docx(), "f.docx", None)
    assert doc.layout is not None
    by = {f.name: f for f in doc.layout.fonts}
    assert abs(by["Calibri"].char_share - 0.8) <= 0.05
    assert abs(by["Comic Sans MS"].char_share - 0.2) <= 0.05
    assert by["Comic Sans MS"].size == 14.0


def test_pasted_text_sections() -> None:
    text = (
        "Jane Doe\njane@example.com\n\nPROFESSIONAL EXPERIENCE:\n" + PAD + "\n\nMY JOURNEY\n" + PAD
    )
    doc = parse_resume(None, None, text)
    assert doc.layout is None and doc.source_type == "text" and doc.page_count == 1
    kinds = [s.kind for s in doc.sections]
    assert kinds == ["contact", "experience", "other"]
    assert covers(doc)


def test_empty_and_too_long() -> None:
    with pytest.raises(ParseError) as e:
        parse_resume(None, None, "short")
    assert e.value.code == "empty_document"
    with pytest.raises(ParseError) as e:
        parse_resume(None, None, "word " * 20_000)
    assert e.value.code == "text_too_long"


def test_clean() -> None:
    assert clean_text("devel-\nopment") == "development"
    assert clean_text("• Led") == "- Led"
    assert clean_text("\u201cquote\u201d  x\ufb01") == '"quote" xfi'
    assert clean_text("a\n\n\n\nb") == "a\n\nb"
    assert clean_text("well-\nKnown") == "well-\nKnown"


def test_phone() -> None:
    assert _phones("2019 - 2023") == []
    assert _phones("(555) 010-2030") == ["(555) 010-2030"]
    assert _phones("+1 555 010 2030") == ["+1 555 010 2030"]


def test_contact_urls() -> None:
    info, _ = extract_contact("see linkedin.com/in/jane and https://github.com/jane", "")
    assert info.linkedin_url == "linkedin.com/in/jane"
    assert len(info.urls) == 2


def test_sections_heading_rules() -> None:
    secs = split_sections("Name\n\nSKILLS:\nPython\n\nThis is a sentence about skills.")
    assert [s.kind for s in secs] == ["contact", "skills"]


def test_performance_two_pages() -> None:
    pdf = mf.two_column_pdf()
    t = time.perf_counter()
    parse_resume(pdf, "t.pdf", None)
    assert time.perf_counter() - t < 1.0


@settings(max_examples=60, deadline=None)
@given(st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=126), min_size=200))
def test_text_property(s: str) -> None:
    try:
        doc = parse_resume(None, None, s)
    except ParseError as e:
        assert e.code in {"empty_document", "text_too_long"}
        return
    assert covers(doc)


def _kinds(doc) -> list[str]:  # type: ignore[no-untyped-def]
    return [s.kind for s in doc.sections]


def test_sidebar_pdf_columns_and_sections():
    doc = parse_resume(mf.sidebar_pdf(), "r.pdf", None)
    assert doc.layout is not None and doc.layout.column_count == 2
    kinds = _kinds(doc)
    for k in ("summary", "experience", "education", "skills"):
        assert k in kinds, kinds
    text = doc.text
    # Main column is read whole before the sidebar: no interleaving of the two columns.
    assert "EXPERIENCE\nBackend Engineer" in text
    assert text.index("EDUCATION") < text.index("SKILLS")
    assert "EXPERIENCE Rust" not in text
    skills = next(s for s in doc.sections if s.kind == "skills")
    assert "Rust, Go, Java" in text[skills.start : skills.end]


def test_sidebar_pdf_implicit_summary():
    doc = parse_resume(mf.sidebar_pdf(), "r.pdf", None)
    s = next(s for s in doc.sections if s.kind == "summary")
    assert s.heading is None
    assert "Backend engineer with eight years" in doc.text[s.start : s.end]
    contact = next(s for s in doc.sections if s.kind == "contact")
    assert "jane@example.com" in doc.text[contact.start : contact.end]


def test_sidebar_docx_table_layout():
    doc = parse_resume(mf.sidebar_docx(), "r.docx", None)
    assert doc.layout is not None and doc.layout.column_count == 2
    kinds = _kinds(doc)
    for k in ("summary", "experience", "education", "skills"):
        assert k in kinds, kinds
    assert "EXPERIENCE Rust" not in doc.text


def test_single_column_unchanged_and_no_false_summary():
    doc = parse_resume(mf.simple_pdf(), "r.pdf", None)
    assert doc.layout is not None and doc.layout.column_count == 1
    assert _kinds(doc).count("summary") == 1
