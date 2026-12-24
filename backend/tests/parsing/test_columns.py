"""Plan 16a A1-A6: column detection, reading order, false positives, warnings."""

import io
import time

import make_fixtures as mf
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

from app.parsing import parse_resume

_LEFT_W = stringWidth("LEFT29 item alpha beta", "Helvetica", 10)
LINE = "Built and maintained reliable data pipelines for analytics"


def _pdf(draw) -> bytes:  # type: ignore[no-untyped-def]
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    draw(c)
    c.save()
    return buf.getvalue()


def _two_cols(left_x: float, right_x: float, rows: int = 30, header: bool = False) -> bytes:
    def draw(c) -> None:  # type: ignore[no-untyped-def]
        y = 740
        if header:
            c.setFont("Helvetica-Bold", 14)
            c.drawString(50, y, "FULL WIDTH HEADING ACROSS BOTH COLUMNS OF THE PAGE HERE")
            y -= 30
        c.setFont("Helvetica", 10)
        for i in range(rows):
            c.drawString(left_x, y, f"LEFT{i} item alpha beta")
            c.drawString(right_x, y, f"RIGHT{i} item gamma delta")
            y -= 14

    return _pdf(draw)


def _parse(data: bytes):  # type: ignore[no-untyped-def]
    return parse_resume(data, "r.pdf", None)


def _no_interleave(text: str) -> None:
    for ln in text.split("\n"):
        assert not ("LEFT" in ln and "RIGHT" in ln), ln


def test_gutter_widths_6_10_30() -> None:
    # left text ends near x=50+~95; right column starts `gap` pt after it
    for gap in (6, 10, 30):
        data = _two_cols(50, 50 + _LEFT_W + gap)
        doc = _parse(data)
        assert doc.layout is not None and doc.layout.column_count == 2, gap
        assert "multi_column_layout" in doc.warnings
        _no_interleave(doc.text)
        assert doc.text.index("LEFT29") < doc.text.index("RIGHT0")


def test_gutter_below_6pt_is_not_a_column() -> None:
    doc = _parse(_two_cols(50, 50 + _LEFT_W + 2))
    assert doc.layout is not None and doc.layout.column_count == 1


def test_sidebar_only_on_first_page() -> None:
    doc = _parse(mf.sidebar_right_pdf())
    assert doc.page_count == 4
    assert doc.layout is not None and doc.layout.column_count == 2
    assert "multi_column_layout" in doc.warnings
    assert "column_order_uncertain" not in doc.warnings
    _, rest = doc.text.split("EXPERIENCE", 1)
    # Pages 2-4 are single column: the experience of all pages comes before the sidebar.
    assert rest.index("Engineer 37") < rest.index("Rust and Go services")
    assert "Rust and Go services" not in doc.text.split("SKILLS")[0]


def test_sidebar_right_sections_and_order() -> None:
    doc = _parse(mf.sidebar_right_pdf())
    kinds = [s.kind for s in doc.sections]
    assert kinds == ["contact", "summary", "experience", "other", "education", "skills"]
    exp = next(s for s in doc.sections if s.kind == "experience")
    body = doc.text[exp.start : exp.end]
    assert "Engineer 1," in body and "Engineer 37," in body
    for word in ("Rust and Go", "Kubernetes", "Prometheus"):
        assert word not in body


def test_sidebar_right_has_no_interleaving_in_page_one() -> None:
    doc = _parse(mf.sidebar_right_pdf())
    for ln in doc.text.split("\n"):
        assert not ("Built service" in ln and "Rust" in ln), ln


def test_sidebar_parse_is_fast() -> None:
    data = mf.sidebar_right_pdf()
    t0 = time.perf_counter()
    _parse(data)
    assert time.perf_counter() - t0 < 1.5


def test_uncertain_sidebar_warns() -> None:
    doc = _parse(mf.sidebar_right_pdf(uncertain=True))
    if doc.layout is not None and doc.layout.column_count == 2:
        assert "column_order_uncertain" in doc.warnings


def test_two_equal_columns_no_interleave() -> None:
    doc = _parse(mf.two_column_pdf())
    assert doc.layout is not None and doc.layout.column_count == 2
    for ln in doc.text.split("\n"):
        assert not ("Left column" in ln and "Right column" in ln), ln


def test_full_width_heading_over_two_columns() -> None:
    doc = _parse(_two_cols(50, 300, header=True))
    assert doc.layout is not None and doc.layout.column_count == 2
    assert doc.text.startswith("FULL WIDTH HEADING")
    _no_interleave(doc.text)


def test_table_pdf_not_confused() -> None:
    doc = _parse(mf.table_pdf())
    assert doc.layout is not None and doc.layout.table_count >= 1


def test_page_with_few_words_is_single_column() -> None:
    def draw(c) -> None:  # type: ignore[no-untyped-def]
        c.setFont("Helvetica", 10)
        c.drawString(50, 700, "Jane Doe")
        c.drawString(400, 700, "Austin, TX")
        c.showPage()
        for i in range(25):
            c.drawString(50, 700 - 14 * i, LINE)

    doc = _parse(_pdf(draw))
    assert doc.layout is not None and doc.layout.column_count == 1


def test_single_column_with_indents_bullets_and_dates() -> None:
    def draw(c) -> None:  # type: ignore[no-untyped-def]
        c.setFont("Helvetica", 10)
        y = 740
        for i in range(30):
            if i % 5 == 0:
                c.drawString(50, y, f"Engineer {i}, Company {i}")
                c.drawRightString(560, y, f"Jan 20{10 + i % 10} - Dec 20{11 + i % 10}")
            else:
                c.drawString(70, y, "\u2022 " + LINE)
            y -= 14

    doc = _parse(_pdf(draw))
    assert doc.layout is not None and doc.layout.column_count == 1
    assert "multi_column_layout" not in doc.warnings


def test_single_column_right_aligned_dates_only() -> None:
    def draw(c) -> None:  # type: ignore[no-untyped-def]
        c.setFont("Helvetica", 10)
        y = 740
        for i in range(30):
            c.drawString(50, y, f"Project {i} delivered for customer {i} with strong results")
            c.drawRightString(560, y, f"{2000 + i}")
            y -= 14

    doc = _parse(_pdf(draw))
    assert doc.layout is not None and doc.layout.column_count == 1
