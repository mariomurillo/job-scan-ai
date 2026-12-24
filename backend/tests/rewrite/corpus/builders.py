"""Build DOCX and PDF resumes from synthetic text (generated at test time, no binaries)."""
# ruff: noqa: E501

import io
import textwrap

import docx
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

HEADINGS = {"SUMMARY", "EXPERIENCE", "EDUCATION", "SKILLS"}


def docx_plain(text: str) -> bytes:
    d = docx.Document()
    for line in text.splitlines():
        if not line.strip():
            continue
        if line in HEADINGS:
            d.add_heading(line.title(), level=2)
        else:
            d.add_paragraph(
                line.removeprefix("- "), style="List Bullet" if line.startswith("- ") else None
            )
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def docx_skills_table(text: str) -> bytes:
    """Same resume, but the SKILLS lines sit in a two-column table."""
    head, _, skills = text.partition("\nSKILLS\n")
    d = docx.Document()
    for line in head.splitlines():
        if line.strip():
            d.add_paragraph(line.removeprefix("- "))
    d.add_paragraph("SKILLS")
    rows = [ln.split(":", 1) for ln in skills.strip().splitlines()]
    t = d.add_table(rows=len(rows), cols=2)
    for r, parts in zip(t.rows, rows, strict=True):
        r.cells[0].text = parts[0] if len(parts) > 1 else "Skills"
        r.cells[1].text = parts[-1].strip()
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _lines(c: canvas.Canvas, x: float, y: float, lines: list[str], wrap: int = 0) -> None:
    if wrap:
        lines = [p for ln in lines for p in (textwrap.wrap(ln, wrap) or [ln])]
    for ln in lines:
        bold = ln in HEADINGS
        c.setFont("Helvetica-Bold" if bold else "Helvetica", 11 if bold else 10)
        c.drawString(x, y, ln.removeprefix("- ") if not bold else ln)
        y -= 15 if not bold else 18


def pdf_single(text: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    _lines(c, 50, 800, [ln for ln in text.splitlines() if ln.strip()])
    c.save()
    return buf.getvalue()


def pdf_sidebar(text: str, side: str) -> bytes:
    """Skills and contact in a narrow sidebar, the rest in the main column."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    i = lines.index("SKILLS")
    side_lines = lines[1:2] + lines[i:]
    main = [lines[0], *lines[2:i]]
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    mx, sx = (50, 400) if side == "right" else (220, 40)
    _lines(c, mx, 800, main, 62 if side == "right" else 60)
    _lines(c, sx, 800, side_lines)
    c.save()
    return buf.getvalue()
