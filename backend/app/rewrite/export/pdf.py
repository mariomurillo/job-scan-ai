"""Optional PDF export with reportlab (extra `pdf`); imported lazily (plan 16e2 / Phase 5)."""

import io
import re
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from app.errors import AppError
from app.rewrite.export.layout import Block
from app.rewrite.export.metrics import get_spec

FONT = "Helvetica"
BOLD = "Helvetica-Bold"
ITALIC = "Helvetica-Oblique"

NAVY_HEX = "#1B365D"
SLATE_HEX = "#2C5282"
CHARCOAL_HEX = "#1F2937"
MUTED_HEX = "#4B5563"

_TTF_DIRS: tuple[Path, ...] = (
    Path("/usr/share/fonts/truetype/dejavu"),
    Path("/usr/share/fonts/truetype/liberation"),
    Path("/usr/share/fonts/dejavu"),
    Path("/Library/Fonts"),
)

_TTF_FAMILIES: tuple[tuple[str, str, str, str, str], ...] = (
    (
        "DejaVuSans",
        "DejaVuSans.ttf",
        "DejaVuSans-Bold.ttf",
        "DejaVuSans-Oblique.ttf",
        "DejaVuSans-BoldOblique.ttf",
    ),
    (
        "LiberationSans",
        "LiberationSans-Regular.ttf",
        "LiberationSans-Bold.ttf",
        "LiberationSans-Italic.ttf",
        "LiberationSans-BoldItalic.ttf",
    ),
)

_PDF_CHAR_MAP = str.maketrans(
    {
        "\u2014": " - ",  # em-dash
        "\u2013": " - ",  # en-dash
        "\u2012": " - ",  # figure dash
        "\u2015": " - ",  # horizontal bar
        "\u2212": "-",  # minus sign
        "\u2018": "'",
        "\u2019": "'",
        "\u201a": "'",
        "\u201b": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u201e": '"',
        "\u201f": '"',
        "\u2022": "-",
        "\u00b7": ",",
        "\u2026": "...",
        "\u00a0": " ",
    }
)


def _pdf_safe(text: str) -> str:
    """Normalize typographic punctuation outside latin-1 before ReportLab encoding."""
    if not text:
        return ""
    cleaned = re.sub(r"\s*\u00b7\s*", ", ", text)
    return re.sub(r" {2,}", " ", cleaned.translate(_PDF_CHAR_MAP))


def _resolve_pdf_fonts() -> tuple[str, str, str]:
    """Register an available Unicode sans-serif TTF family, or fall back to Helvetica."""
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFError, TTFont
    except ImportError:
        return (FONT, BOLD, ITALIC)

    registered = set(pdfmetrics.getRegisteredFontNames())
    for family, reg_file, bold_file, italic_file, bold_italic_file in _TTF_FAMILIES:
        reg_name = family
        bold_name = f"{family}-Bold"
        italic_name = f"{family}-Oblique"
        bold_italic_name = f"{family}-BoldOblique"
        if {reg_name, bold_name, italic_name}.issubset(registered):
            return (reg_name, bold_name, italic_name)
        for directory in _TTF_DIRS:
            reg_path = directory / reg_file
            bold_path = directory / bold_file
            italic_path = directory / italic_file
            if not (reg_path.is_file() and bold_path.is_file() and italic_path.is_file()):
                continue
            try:
                pdfmetrics.registerFont(TTFont(reg_name, str(reg_path)))
                pdfmetrics.registerFont(TTFont(bold_name, str(bold_path)))
                pdfmetrics.registerFont(TTFont(italic_name, str(italic_path)))
                bold_italic_path = directory / bold_italic_file
                if bold_italic_path.is_file():
                    pdfmetrics.registerFont(TTFont(bold_italic_name, str(bold_italic_path)))
                    bi_ref = bold_italic_name
                else:
                    bi_ref = bold_name
                pdfmetrics.registerFontFamily(
                    reg_name,
                    normal=reg_name,
                    bold=bold_name,
                    italic=italic_name,
                    boldItalic=bi_ref,
                )
                return (reg_name, bold_name, italic_name)
            except (OSError, ValueError, TTFError):
                continue
    return (FONT, BOLD, ITALIC)


def pdf_available() -> bool:
    try:
        import reportlab  # noqa: F401
    except ImportError:
        return False
    return True


def _entry_header_markup(text: str, secondary: str, right: str, meta_pt: float) -> str:
    left_parts: list[str] = []
    if text:
        left_parts.append(f"<b>{escape(text)}</b>")
    if secondary:
        if text:
            left_parts.append(f' <font color="{MUTED_HEX}">-</font> ')
        left_parts.append(f'<b><font color="{SLATE_HEX}">{escape(secondary)}</font></b>')
    parts: list[str] = []
    if left_parts:
        parts.append("".join(left_parts))
    if right:
        meta = f'<font color="{MUTED_HEX}" size="{meta_pt:g}">{escape(right)}</font>'
        if parts:
            parts.append(f' <font color="{MUTED_HEX}">|</font> {meta}')
        else:
            parts.append(meta)
    return "".join(parts)


def to_pdf(blocks: list[Block], page_size: str = "A4", density: str = "normal") -> bytes:
    try:
        from reportlab.lib.colors import HexColor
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

    font_reg, font_bold, font_italic = _resolve_pdf_fonts()
    use_unicode = font_reg != FONT

    safe_blocks: list[tuple[Block, str, str, str]] = []
    for b in blocks:
        t, sec, right = _pdf_safe(b.text), _pdf_safe(b.secondary), _pdf_safe(b.right)
        if not use_unicode:
            for field_val in (t, sec, right):
                try:
                    field_val.encode("latin-1")
                except UnicodeEncodeError as exc:
                    raise AppError(
                        "pdf_charset_unsupported",
                        "This resume has characters PDF export cannot write. Use DOCX instead.",
                        422,
                    ) from exc
        safe_blocks.append((b, t, sec, right))

    spec = get_spec("pdf", density)
    margin = spec.margin_mm * mm

    def st(name: str, font: str, size: float, color_hex: str, **kw: Any) -> ParagraphStyle:
        return ParagraphStyle(
            name,
            fontName=font,
            fontSize=size,
            leading=size * spec.leading,
            textColor=HexColor(color_hex),
            **kw,
        )

    styles = {
        "name": st("name", font_bold, spec.name_pt, NAVY_HEX, spaceAfter=spec.space_after_pt),
        "headline": st(
            "headline",
            font_bold,
            spec.body_pt,
            SLATE_HEX,
            spaceAfter=spec.para_after_pt,
        ),
        "contact": st(
            "contact",
            font_reg,
            spec.meta_pt,
            MUTED_HEX,
            spaceAfter=spec.space_after_pt,
        ),
        "heading": st(
            "heading",
            font_bold,
            spec.heading_pt,
            NAVY_HEX,
            spaceBefore=spec.heading_before_pt,
            spaceAfter=spec.space_after_pt,
            keepWithNext=True,
        ),
        "entry_header": st(
            "entry_header",
            font_reg,
            spec.body_pt,
            CHARCOAL_HEX,
            spaceBefore=spec.entry_before_pt,
            spaceAfter=spec.entry_after_pt,
            keepWithNext=True,
        ),
        "title": st(
            "title",
            font_bold,
            spec.body_pt,
            CHARCOAL_HEX,
            spaceAfter=spec.para_after_pt,
            keepWithNext=True,
        ),
        "bullet": st(
            "bullet",
            font_reg,
            spec.body_pt,
            CHARCOAL_HEX,
            leftIndent=spec.bullet_indent_pt,
            bulletIndent=max(4.0, spec.bullet_indent_pt * 0.45),
            spaceAfter=spec.bullet_after_pt,
        ),
        "tech_stack": st(
            "tech_stack",
            font_italic,
            spec.meta_pt,
            MUTED_HEX,
            spaceBefore=spec.tech_before_pt,
            spaceAfter=spec.tech_after_pt,
        ),
        "skill_group": st(
            "skill_group",
            font_reg,
            spec.body_pt,
            CHARCOAL_HEX,
            spaceAfter=spec.para_after_pt,
        ),
    }
    base = st("base", font_reg, spec.body_pt, CHARCOAL_HEX, spaceAfter=spec.para_after_pt)
    buf = io.BytesIO()
    pdf = SimpleDocTemplate(
        buf,
        pagesize=A4 if page_size == "A4" else LETTER,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=margin,
        bottomMargin=margin,
        author="",
        title="",
        subject="",
        creator="",
        producer="",
        invariant=1,
    )
    flow: list[object] = []
    for b, t, sec, right in safe_blocks:
        if b.kind == "bullet":
            flow.append(
                Paragraph(
                    escape(t),
                    styles["bullet"],
                    bulletText=spec.bullet_prefix.strip() or "-",
                )
            )
            continue
        if b.kind == "entry_header":
            markup = _entry_header_markup(t, sec, right, spec.meta_pt)
        elif b.kind == "tech_stack":
            markup = (
                f"<b><i>{escape(t)}:</i></b> <i>{escape(sec)}</i>" if sec else f"<i>{escape(t)}</i>"
            )
        elif b.kind == "skill_group":
            markup = f"<b>{escape(t)}:</b> {escape(sec)}" if sec else f"<b>{escape(t)}</b>"
        else:
            markup = escape(t)
        flow.append(Paragraph(markup, styles.get(b.kind, base)))
    if not flow:
        flow.append(Spacer(1, 1))
    pdf.build(flow)
    return buf.getvalue()
