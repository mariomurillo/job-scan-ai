from __future__ import annotations

import io

import pdfplumber
import pytest

from app.rewrite.export.layout import Block, _EntryBuf, _flush_entry, normalize_date_range
from app.rewrite.export.pdf import pdf_available, to_pdf


def test_normalize_date_range_and_entry_header_separator() -> None:
    assert normalize_date_range("Aug 2020-Apr 2022") == "Aug 2020 \u2013 Apr 2022"
    assert normalize_date_range("Jul 2022 - Apr 2023") == "Jul 2022 \u2013 Apr 2023"

    buf = _EntryBuf(
        titles=["Java Software Developer \u2014 Heinsohn (Client: Protecci\u00f3n)"],
        dates=["Mar 2011-Apr 2013"],
    )
    out: list[Block] = []
    _flush_entry(out, buf)

    header = next(block for block in out if block.kind == "entry_header")
    assert header.text == "Java Software Developer"
    assert header.secondary == "Heinsohn (Client: Protecci\u00f3n)"
    assert header.right == "Mar 2011 \u2013 Apr 2013"


def test_pdf_export_ats_roundtrip_extracts_clean_linear_text() -> None:
    if not pdf_available():
        pytest.skip("reportlab not installed")

    blocks = [
        Block("name", "MARIO MURILLO"),
        Block("heading", "Professional Experience"),
        Block(
            "entry_header",
            text="Senior Software Engineer",
            secondary="Appgate",
            right="Remote | May 2023 \u2013 Present",
        ),
        Block(
            "bullet",
            (
                "Built AI-enabled engineering workflows with CI/CD pipelines "
                "and high-volume PostgreSQL tuning."
            ),
        ),
        Block(
            "entry_header",
            text="Java Software Developer",
            secondary="Heinsohn (Client: Protecci\u00f3n)",
            right="Colombia | Mar 2011 \u2013 Apr 2013",
        ),
        Block("heading", "Certifications, Training & Awards"),
        Block(
            "para",
            "Oracle Certified Professional, Java SE 6 Programmer \u2014 Oracle (Dec 2011)",
        ),
    ]

    data = to_pdf(blocks, page_size="A4", density="normal")
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        extracted = "\n".join((page.extract_text() or "") for page in pdf.pages)

    assert "AI-enabled" in extracted
    assert "Al-enabled" not in extracted
    assert "CI/CD" in extracted
    assert "May 2023 - Present" in extracted
    assert "Mar 2011 - Apr 2013" in extracted
    assert "Java Software Developer - Heinsohn" in extracted

    heading_pos = extracted.index("Certifications, Training & Awards")
    cert_pos = extracted.index("Oracle Certified Professional")
    date_pos = extracted.index("Dec 2011")
    assert heading_pos < cert_pos
    assert heading_pos < date_pos
