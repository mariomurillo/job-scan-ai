"""Programmatic fixtures for parsing tests (no real resumes)."""

import io
import struct
import zlib

import docx
from docx.oxml import parse_xml
from docx.shared import Pt
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from reportlab.pdfgen.canvas import Canvas

FILLER = (
    "Built and maintained data pipelines using Python and SQL, improving report "
    "latency by 40 percent across several teams "
    "and projects over the years."
)

SIMPLE_LINES = [
    ("Helvetica-Bold", 16, "Jane Doe"),
    ("Helvetica", 11, "jane@example.com | (555) 010-2030 | Austin, TX"),
    ("", 0, ""),
    ("Helvetica-Bold", 12, "SUMMARY"),
    ("Helvetica", 11, "Data analyst with five years of experience in analytics."),
    ("", 0, ""),
    ("Helvetica-Bold", 12, "EXPERIENCE"),
    ("Helvetica", 11, "Senior Analyst, Acme Corp, 2019 - 2023"),
    ("Helvetica", 11, FILLER[:70]),
    ("Helvetica", 11, FILLER[70:]),
    ("", 0, ""),
    ("Helvetica-Bold", 12, "EDUCATION"),
    ("Helvetica", 11, "B.S. Statistics, State University, 2018"),
    ("", 0, ""),
    ("Helvetica-Bold", 12, "SKILLS"),
    ("Helvetica", 11, "Python, SQL, Tableau, Excel, project management, communication"),
]


def _pdf(draw) -> bytes:  # type: ignore[no-untyped-def]
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    draw(c)
    c.save()
    return buf.getvalue()


def simple_pdf() -> bytes:
    def draw(c: Canvas) -> None:
        y = 740
        for font, size, text in SIMPLE_LINES:
            if not text:
                y -= 10
                continue
            c.setFont(font, size)
            c.drawString(72, y, text)
            y -= 16

    return _pdf(draw)


def two_column_pdf() -> bytes:
    def draw(c: Canvas) -> None:
        c.setFont("Helvetica", 10)
        y = 720
        for i in range(30):
            left = (
                "LEFT_MARKER_START"
                if i == 0
                else ("LEFT_MARKER_END" if i == 29 else f"Left column line {i} skills python sql")
            )
            right = (
                "RIGHT_MARKER_START"
                if i == 0
                else ("RIGHT_MARKER_END" if i == 29 else f"Right column line {i} experience work")
            )
            c.drawString(50, y, left)
            c.drawString(340, y, right)
            y -= 14

    return _pdf(draw)


def table_pdf() -> bytes:
    def draw(c: Canvas) -> None:
        c.setFont("Helvetica", 11)
        for i, line in enumerate(SIMPLE_LINES[:8]):
            c.drawString(72, 740 - 16 * i, line[2] or " ")
        x0, y0, cw, rh = 72, 500, 120, 24
        for r in range(4):
            for col in range(3):
                c.rect(x0 + col * cw, y0 - r * rh, cw, rh)
                c.drawString(x0 + col * cw + 4, y0 - r * rh + 8, f"Cell {r}{col} data text")
        for i in range(6):
            c.drawString(72, 360 - 16 * i, FILLER[:80])

    return _pdf(draw)


def image_only_pdf() -> bytes:
    def draw(c: Canvas) -> None:
        c.rect(100, 100, 200, 200, fill=1)

    return _pdf(draw)


def encrypted_pdf() -> bytes:
    buf = io.BytesIO()
    from reportlab.lib import pdfencrypt

    c = canvas.Canvas(
        buf, pagesize=letter, encrypt=pdfencrypt.StandardEncryption("secret", canPrint=0)
    )
    c.drawString(72, 700, "hidden text " * 20)
    c.save()
    return buf.getvalue()


def corrupt_pdf() -> bytes:
    import random

    rnd = random.Random(7)
    return b"%PDF-" + bytes(rnd.randrange(256) for _ in range(2000))


def _png() -> bytes:
    def chunk(tag: bytes, body: bytes) -> bytes:
        return (
            struct.pack(">I", len(body))
            + tag
            + body
            + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)
        )

    raw = b"\x00\xff\x00\x00" * 4
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * 4 for _ in range(4))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def _save(d: "docx.document.Document") -> bytes:
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _base_docx() -> "docx.document.Document":
    d = docx.Document()
    d.add_paragraph("Jane Doe")
    d.add_paragraph("SUMMARY")
    d.add_paragraph("Data analyst with experience in analytics and reporting.")
    d.add_paragraph("EXPERIENCE")
    for _ in range(2):
        d.add_paragraph(FILLER)
    d.add_paragraph("EDUCATION")
    d.add_paragraph("B.S. Statistics, State University, 2018")
    return d


def table_docx() -> bytes:
    d = _base_docx()
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text = "Python"
    t.cell(0, 1).text = "SQL"
    t.cell(1, 0).text = "Excel"
    t.cell(1, 1).text = "Tableau"
    return _save(d)


def image_docx() -> bytes:
    d = _base_docx()
    d.add_picture(io.BytesIO(_png()))
    return _save(d)


def header_contact_docx() -> bytes:
    d = _base_docx()
    d.sections[0].header.paragraphs[0].text = "header_person@example.com | (555) 010-2030"
    return _save(d)


def textbox_docx() -> bytes:
    d = _base_docx()
    xml = (
        '<w:r xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:pict><w:txbxContent><w:p><w:r><w:t>TEXTBOX_CONTENT skills</w:t></w:r></w:p>"
        "</w:txbxContent></w:pict></w:r>"
    )
    d.add_paragraph()._p.append(parse_xml(xml))
    return _save(d)


def fonts_docx() -> bytes:
    d = docx.Document()
    p = d.add_paragraph()
    r = p.add_run("a" * 800)
    r.font.name, r.font.size = "Calibri", Pt(11)
    r = p.add_run("b" * 200)
    r.font.name, r.font.size = "Comic Sans MS", Pt(14)
    d.add_paragraph("EXPERIENCE")
    return _save(d)


SIDEBAR_MAIN = [
    ("Helvetica-Bold", 16, "Jane Doe"),
    ("Helvetica", 10, "jane@example.com | (555) 010-2030 | Austin, TX"),
    ("", 0, ""),
    ("Helvetica", 10, "Backend engineer with eight years of experience building reliable services"),
    ("Helvetica", 10, "and mentoring teams. Focused on clean design, testing and delivery speed"),
    ("Helvetica", 10, "for large scale products used by many customers."),
    ("", 0, ""),
    ("Helvetica-Bold", 12, "EXPERIENCE"),
    ("Helvetica-Bold", 10, "Backend Engineer, Acme Corp, Jan 2018 - Present"),
    ("Helvetica", 10, "Built payment services and reduced latency by 30 percent for users."),
    ("Helvetica", 10, "Led code reviews and improved release quality across three teams."),
    ("Helvetica-Bold", 10, "Software Developer, Globex, Jan 2015 - Dec 2017"),
    ("Helvetica", 10, "Maintained internal tools and wrote automated tests for core modules."),
    ("", 0, ""),
    ("Helvetica-Bold", 12, "EDUCATION"),
    ("Helvetica", 10, "B.S. Computer Science, State University, 2014"),
]
SIDEBAR_SIDE = [
    (None, 0, ""),
    ("Helvetica-Bold", 12, "SKILLS"),
    ("Helvetica", 10, "Rust, Go, Java"),
    ("Helvetica", 10, "Docker, Kubernetes"),
    ("Helvetica", 10, "PostgreSQL, Redis"),
    ("Helvetica", 10, "GitHub, CI/CD"),
    ("", 0, ""),
    ("Helvetica-Bold", 12, "LANGUAGES"),
    ("Helvetica", 10, "English"),
    ("Helvetica", 10, "Spanish"),
]


def sidebar_pdf() -> bytes:
    """Wide main column on the left and a narrow sidebar (skills, languages) on the right."""

    def draw(c: Canvas) -> None:
        for items, x, top, step in ((SIDEBAR_MAIN, 50, 740, 16), (SIDEBAR_SIDE, 430, 700, 28)):
            y = top
            for font, size, text in items:
                if not text:
                    y -= step // 2
                    continue
                c.setFont(font, size)
                c.drawString(x, y, text)
                y -= step

    return _pdf(draw)


def sidebar_docx() -> bytes:
    """Table-based layout: a wide main cell and a narrow sidebar cell."""
    d = docx.Document()
    table = d.add_table(rows=1, cols=2)
    main, side = table.rows[0].cells
    for _font, _size, text in SIDEBAR_MAIN:
        main.add_paragraph(text)
    for _font, _size, text in SIDEBAR_SIDE:
        side.add_paragraph(text)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Plan 16a fixtures (synthetic): sidebar on one page only, variable gutters.
# ---------------------------------------------------------------------------
_MAIN_W = 330.0
_SIDE_WORDS = [
    "Rust and Go services",
    "Docker and Kubernetes",
    "PostgreSQL and Redis",
    "Terraform and Ansible",
    "Linux administration basics",
    "Kafka event streaming",
    "Python and Django",
    "GraphQL and REST APIs",
    "Prometheus and Grafana",
    "Git and code review",
]
_SUMMARY = (
    "Backend engineer with eight years of experience building payment services. "
    "Focused on reliability, clear APIs, observability and mentoring junior developers "
    "across several teams and projects over the years."
)


def _entry(n: int) -> list[tuple[str, str]]:
    return [
        ("Helvetica-Bold", f"Engineer {n}, Company {n}, 20{10 + n} - 20{11 + n}"),
        ("Helvetica", f"Built service number {n} and reduced latency by {n + 10} percent."),
        ("Helvetica", f"Led reviews and improved release quality on project {n}."),
        ("Helvetica", f"Wrote automated tests and documentation for module {n}."),
    ]


def sidebar_right_pdf(gap: float = 10.0, uncertain: bool = False) -> bytes:
    """4 pages; right sidebar only on page 1; gutter of `gap` pt right of the main column."""
    side_x = 50 + _MAIN_W + gap
    rows = 4 if uncertain else 10

    def draw(c: Canvas) -> None:
        c.setFont("Helvetica-Bold", 16)
        c.drawString(50, 750, "Jane Doe")
        c.setFont("Helvetica", 10)
        c.drawString(50, 734, "jane@example.com | (555) 010-2030 | Austin, TX")
        y = 712
        words = _SUMMARY.split()
        for chunk in (words[:7], words[7:14], words[14:21], words[21:28], words[28:]):
            c.drawString(50, y, " ".join(chunk))
            y -= 14
        # Sidebar (page 1 only), starting level with the EXPERIENCE heading.
        sy = y - 14
        c.setFont("Helvetica-Bold", 12)
        c.drawString(side_x, sy, "SKILLS")
        c.setFont("Helvetica", 10)
        for word in _SIDE_WORDS[:rows]:
            sy -= 26
            c.drawString(side_x, sy, word)
        y -= 14
        c.setFont("Helvetica-Bold", 12)
        c.drawString(50, y, "EXPERIENCE")
        y -= 16
        for n in range(1, 38):
            for font, text in _entry(n):
                if y < 60:
                    c.showPage()
                    y = 740
                c.setFont(font, 10)
                c.drawString(50, y, text)
                y -= 14
            if n == 1:
                c.setFont("Helvetica", 10)
                c.drawString(50, y, "Long line stretching to the right edge of the main column.")
                y -= 14
        for head, line in (
            ("\u2022 AWARDS", "Engineering excellence award, Company 3, 2019"),
            ("EDUCATION", "B.S. Computer Science, State University, 2014"),
        ):
            y -= 10
            if y < 100:
                c.showPage()
                y = 740
            c.setFont("Helvetica-Bold", 12)
            c.drawString(50, y, head)
            y -= 16
            c.setFont("Helvetica", 10)
            c.drawString(50, y, line)
            y -= 14

    return _pdf(draw)
