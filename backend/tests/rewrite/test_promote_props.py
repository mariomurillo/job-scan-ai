"""Plan 19a/19d: determinism, purity, performance, properties, file variants."""

import io
import sys
import time
from pathlib import Path

import docx
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

sys.path.insert(0, str(Path(__file__).parent))
from corpus import CASES  # noqa: E402
from promote_helpers import EXP, HEAD, JOB1, JOB2, doc, raw_doc  # noqa: E402
from samples_en import ALL  # noqa: E402

from app.parsing import parse_resume  # noqa: E402
from app.rewrite.promote import find_promotions  # noqa: E402


def _all_texts() -> list[str]:
    return [c.text for c in CASES if c.text] + list(ALL.values())


def _parsed_all():  # type: ignore[no-untyped-def]
    for c in CASES:
        yield parse_resume(c.data, c.filename, c.text)
    for t in ALL.values():
        yield parse_resume(None, None, t)


def test_existing_corpus_unchanged() -> None:
    for d in _parsed_all():
        assert find_promotions(d).zones == ()


def test_determinism_idempotence_no_mutation() -> None:
    d = doc(f"{HEAD}{EXP}ADDITIONAL INFORMATION\n{JOB1}\n{JOB2}")
    before = d.model_dump_json()
    first = find_promotions(d)
    assert find_promotions(d) == first and d.model_dump_json() == before
    assert len(first.zones[0].blocks) == 2


def test_performance_3000_words() -> None:
    filler = "\n".join(
        f"- Delivered service number {i} with measurable results" for i in range(400)
    )
    d = raw_doc(f"{HEAD}{EXP}ADDITIONAL INFORMATION\n{JOB1}{filler}\n")
    assert len(d.text.split()) > 3000
    t = time.perf_counter()
    find_promotions(d)
    assert time.perf_counter() - t < 1.0


def _docx(job_lines: list[str]) -> bytes:
    d = docx.Document()
    for line in ["Alex Sample", "SUMMARY", "Engineer who builds reliable backend services.", ""]:
        d.add_paragraph(line)
    d.add_paragraph("EXPERIENCE")
    d.add_paragraph("Senior Engineer, Acme Corp | 2018 - 2021")
    d.add_paragraph("\u2022 Built reliable services for many customers and kept uptime high")
    d.add_paragraph("")
    d.add_paragraph("ADDITIONAL INFORMATION")
    for line in job_lines:
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def test_docx_unknown_heading() -> None:
    data = _docx(
        ["Staff Engineer, Globex Inc | Jan 2022 - Present", "\u2022 Led the platform team"]
    )
    d = parse_resume(data, "cv.docx", None)
    p = find_promotions(d)
    assert len(p.zones) == 1 and len(p.zones[0].blocks) == 1


def _pdf(main: list[str], side: list[str]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for x, lines in ((50, main), (400, side)):
        y = 800
        for ln in lines:
            c.setFont("Helvetica-Bold" if ln.isupper() else "Helvetica", 10)
            c.drawString(x, y, ln)
            y -= 15
    c.save()
    return buf.getvalue()


def _sidebar_pdf(job: str) -> bytes:
    main = ["Alex Sample", "SUMMARY", "Engineer who builds reliable backend services.", ""]
    main += ["EXPERIENCE", "Senior Engineer, Acme Corp | 2018 - 2021", "- Built reliable APIs"]
    main += [f"Extra line number {i} about reliable delivery of services" for i in range(30)]
    side = ["ADDITIONAL INFORMATION", job, "- Ran the platform"]
    return _pdf(main, side + [f"Side line {i} python sql docker" for i in range(25)])


def test_pdf_sidebar_requires_title_word() -> None:
    d = parse_resume(_sidebar_pdf("Globex Inc | 2020 - 2022"), "cv.pdf", None)
    assert d.layout is not None and d.layout.column_count > 1
    p = find_promotions(d)
    assert p.zones == () and p.skipped == ("promote_skip_columns",)


def test_pdf_sidebar_with_title_word_promotes() -> None:
    d = parse_resume(_sidebar_pdf("Staff Engineer, Globex Inc | 2020 - 2022"), "cv.pdf", None)
    assert len(find_promotions(d).zones) == 1


def test_pdf_single_column_promotes() -> None:
    lines = ["Alex Sample", "SUMMARY", "Engineer who builds reliable backend services.", ""]
    lines += ["EXPERIENCE", "Senior Engineer, Acme Corp | 2018 - 2021", "- Built reliable APIs"]
    lines += ["", "ADDITIONAL INFORMATION", "Globex Inc | 2020 - 2022", "- Ran the platform"]
    lines += [f"Filler line {i} about reliable delivery of services" for i in range(8)]
    lines.insert(8, "")
    d = parse_resume(_pdf(lines, []), "cv.pdf", None)
    assert len(find_promotions(d).zones) == 1


@settings(max_examples=200, deadline=None, suppress_health_check=list(HealthCheck))
@given(st.lists(st.sampled_from([
    "ADDITIONAL INFORMATION", "Other Roles", "", "- bullet text", "Engineer, Acme | 2019 - 2021",
    "Skills", "Languages: English", "2020 - Present", "plain words here", "OTHER", "• dot",
]), max_size=30))  # fmt: skip
def test_property_structured(lines: list[str]) -> None:
    d = raw_doc("\n".join(lines))
    p = find_promotions(d)
    n = len(d.text)
    for z in p.zones:
        assert 0 <= z.start <= z.end <= n
        last = z.start
        for blk in z.blocks:
            spans = [*blk.header, *blk.body]
            for a, b in spans:
                assert z.start <= a <= b <= z.end
            assert blk.header[0][0] >= last
            last = max(b for _, b in spans)


@settings(max_examples=200, deadline=None)
@given(st.text(max_size=400))
def test_property_random_text(text: str) -> None:
    p = find_promotions(raw_doc(text))
    assert list(p.skipped) == sorted(set(p.skipped))


@pytest.mark.parametrize("bad", ["\x00\x00", "\n" * 50, "é" * 500])
def test_odd_inputs(bad: str) -> None:
    assert find_promotions(raw_doc(bad)).zones == ()
