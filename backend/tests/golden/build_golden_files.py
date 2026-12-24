"""Generate resume.pdf / resume.docx for the golden cases (fictional people only).

Run: python tests/golden/build_golden_files.py
"""

import io
import sys
from pathlib import Path

import docx
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

CASES = Path(__file__).parent / "cases"

LEFT = [
    "Nadia Okafor",
    "nadia.okafor@example.com",
    "(555) 010-6677",
    "Chicago, IL",
    "",
    "SKILLS",
    "SQL, Python, Tableau",
    "Excel, data analysis",
    "communication",
    *[f"Skill note {i}: reporting and analysis" for i in range(1, 18)],
]
RIGHT = [
    "EXPERIENCE",
    "Data Analyst, Globex Corp, 2020 - 2024",
    "Built SQL reports and Python scripts, cutting turnaround by 35%.",
    "Created Tableau dashboards used by 80 managers.",
    "",
    "EDUCATION",
    "B.S. Statistics, State University, 2019",
    *[f"Project note {i}: delivered analytics work" for i in range(1, 18)],
]


def build_pdf() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.setFont("Helvetica", 10)
    y = 720
    for i in range(max(len(LEFT), len(RIGHT))):
        if i < len(LEFT):
            c.drawString(50, y, LEFT[i])
        if i < len(RIGHT):
            c.drawString(320, y, RIGHT[i])
        y -= 14
    # a small bordered table (grid lines) with skill levels
    x0, y0, cw, rh = 50, 170, 110, 22
    rows = [("Tool", "Years", "Level"), ("SQL", "5", "Expert"), ("Python", "4", "Advanced")]
    for r, row in enumerate(rows):
        for col, cell in enumerate(row):
            c.rect(x0 + col * cw, y0 - r * rh, cw, rh)
            c.drawString(x0 + col * cw + 4, y0 - r * rh + 7, cell)
    c.save()
    return buf.getvalue()


def build_docx() -> bytes:
    d = docx.Document()
    d.sections[0].header.paragraphs[
        0
    ].text = "Tomas Reyes | tomas.reyes@example.com | (555) 010-8123"
    d.add_paragraph("SUMMARY")
    d.add_paragraph(
        "Business Analyst with four years of experience in SQL, Excel and data analysis, "
        "with strong communication and stakeholder management."
    )
    d.add_paragraph("EXPERIENCE")
    d.add_paragraph("Business Analyst, Initech, 2020 - 2024")
    d.add_paragraph("Analyzed operations data with SQL and Excel, saving 15 hours per week.")
    d.add_paragraph("Presented findings to stakeholders and improved forecast accuracy by 20%.")
    d.add_paragraph("EDUCATION")
    d.add_paragraph("B.B.A. Business Administration, Lakeside University, 2019")
    d.add_paragraph("SKILLS")
    d.add_paragraph("SQL, Excel, data analysis, communication, stakeholder management")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def main() -> None:
    (CASES / "pdf_two_columns_table" / "resume.pdf").write_bytes(build_pdf())
    (CASES / "docx_header_contact" / "resume.docx").write_bytes(build_docx())
    print("golden files written", file=sys.stderr)


if __name__ == "__main__":
    main()
