"""Optional PDF export with reportlab (extra `pdf`); imported lazily (plan 16e2)."""

import io
from xml.sax.saxutils import escape

from app.errors import AppError
from app.rewrite.export.layout import Block
from app.rewrite.export.metrics import get_spec

FONT, BOLD = "Helvetica", "Helvetica-Bold"


def pdf_available() -> bool:
    try:
        import reportlab  # noqa: F401
    except ImportError:
        return False
    return True


def to_pdf(blocks: list[Block], page_size: str = "A4", density: str = "normal") -> bytes:
    try:
        from reportlab.lib.pagesizes import A4, LETTER
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    except ImportError as exc:
        raise AppError(
            "pdf_unavailable",
            'PDF export needs the optional extra: pip install -e "backend[pdf]".',
            501,
        ) from exc
    for b in blocks:
        try:
            b.text.encode("latin-1")
        except UnicodeEncodeError as exc:
            raise AppError(
                "pdf_charset_unsupported",
                "This resume has characters PDF export cannot write. Use DOCX instead.",
                422,
            ) from exc

    spec = get_spec("pdf", density)
    margin = spec.margin_mm * mm

    def st(name: str, font: str, size: float, **kw: float) -> ParagraphStyle:
        return ParagraphStyle(name, fontName=font, fontSize=size, leading=size * spec.leading, **kw)

    styles = {
        "name": st("name", BOLD, spec.name_pt, spaceAfter=spec.space_after_pt),
        "heading": st(
            "heading", BOLD, spec.heading_pt, spaceBefore=spec.heading_before_pt,
            spaceAfter=spec.space_after_pt,
        ),
        "title": st("title", BOLD, spec.body_pt, spaceAfter=spec.para_after_pt),
        "bullet": st(
            "bullet", FONT, spec.body_pt, leftIndent=spec.bullet_indent_pt,
            spaceAfter=spec.bullet_after_pt,
        ),
    }  # fmt: skip
    base = st("base", FONT, spec.body_pt, spaceAfter=spec.para_after_pt)
    buf = io.BytesIO()
    pdf = SimpleDocTemplate(
        buf, pagesize=A4 if page_size == "A4" else LETTER, leftMargin=margin,
        rightMargin=margin, topMargin=margin, bottomMargin=margin, author="", title="",
        subject="", creator="", producer="", invariant=1,
    )  # fmt: skip
    flow: list[object] = []
    for b in blocks:
        text = escape(b.text)
        if b.kind == "bullet":
            text = spec.bullet_prefix + text
        flow.append(Paragraph(text, styles.get(b.kind, base)))
    if not flow:
        flow.append(Spacer(1, 1))
    pdf.build(flow)
    return buf.getvalue()
