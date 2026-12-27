import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "parsing"))
import make_fixtures as fx  # noqa: E402
import samples_en as en  # noqa: E402

from app.parsing import parse_resume  # noqa: E402
from app.rewrite import build_resume_model  # noqa: E402
from app.schemas import ParsedDocument, ResumeModel  # noqa: E402


def parse(text: str) -> ParsedDocument:
    return parse_resume(None, None, text)


def entries(m: ResumeModel) -> list[tuple[str | None, str | None, str | None, int]]:
    def s(x: str | None) -> str | None:
        return m.spans[x].text if x else None

    return [(s(e.title), s(e.company), s(e.dates), len(e.bullets)) for e in m.experience]


def check_invariants(doc: ParsedDocument, m: ResumeModel) -> None:
    spans = sorted(m.spans.values(), key=lambda sp: (sp.start, sp.end))
    for sp in spans:
        assert 0 <= sp.start < sp.end <= len(doc.text)
        assert doc.text[sp.start : sp.end] == sp.text
        assert sp.text == sp.text.strip()
    for a, b in zip(spans, spans[1:], strict=False):
        assert a.end <= b.start, (a, b)
    assert 0.0 <= m.coverage <= 1.0


def test_golden_bullets() -> None:
    doc = parse(en.RESUME_BULLETS)
    m = build_resume_model(doc)
    check_invariants(doc, m)
    assert entries(m) == [
        ("Senior Backend Engineer", "Orbit Systems", "Jan 2020 - Present", 2),
        ("Backend Developer", "Lumen Works", "2016 - 2019", 2),
    ]
    assert [m.spans[x].text for x in m.header][:1] == ["Alex Sample"]
    assert m.spans[m.header[0]].kind == "name"
    assert [m.spans[x].text for x in m.skills] == [
        "Languages",
        "Python",
        "SQL",
        "Go",
        "Tools",
        "Docker",
        "Kubernetes",
        "Git",
    ]
    assert len(m.summary) == 2 and len(m.education) == 1
    assert "python" in m.facts.skills and m.facts.skills["python"]
    assert "40%" in m.facts.numbers


def test_golden_title_below() -> None:
    doc = parse(en.RESUME_TITLE_BELOW)
    m = build_resume_model(doc)
    check_invariants(doc, m)
    assert entries(m) == [
        ("Data Analyst", "Cobalt Analytics", "Mar 2019 - Present", 2),
        ("Junior Analyst", "Fernway Retail", "2015 - 2019", 1),
    ]


def test_golden_paragraphs() -> None:
    doc = parse(en.RESUME_PARAGRAPHS)
    m = build_resume_model(doc)
    check_invariants(doc, m)
    got = entries(m)
    assert got[0][:3] == ("Project Manager", "Granite Labs", "2018 - 2023")
    assert got[0][3] == 3  # three sentences
    assert got[1][:3] == ("Project Coordinator", "Pine Studio", "2014 - 2018")
    assert [e.location is not None for e in m.experience] == [True, False]
    assert m.spans[m.experience[0].location or ""].text == "Austin, TX"


def test_experience_order_is_resume_order() -> None:
    m = build_resume_model(parse(en.RESUME_BULLETS))
    starts = [m.spans[e.dates].start for e in m.experience if e.dates]
    assert starts == sorted(starts)
    assert [e.id for e in m.experience] == ["e1", "e2"]


def test_no_experience_resume() -> None:
    doc = parse(en.RESUME_NO_EXPERIENCE)
    m = build_resume_model(doc)
    check_invariants(doc, m)
    assert m.experience == []
    assert len(m.projects) == 2 and m.education


def test_unclear_header_stays_unsplit() -> None:
    text = en.RESUME_BULLETS.replace(
        "Senior Backend Engineer, Orbit Systems, Jan 2020 - Present", "Orbit Systems 2020 - Present"
    )
    m = build_resume_model(parse(text))
    first = m.experience[0]
    assert first.title is None and first.company is None
    assert [m.spans[x].text for x in first.other] == ["Orbit Systems"]


def test_deterministic() -> None:
    doc = parse(en.RESUME_BULLETS)
    assert build_resume_model(doc) == build_resume_model(doc)


@pytest.mark.parametrize(
    ("name", "data", "fname"),
    [
        ("sidebar_pdf", fx.sidebar_pdf, "a.pdf"),
        ("sidebar_docx", fx.sidebar_docx, "a.docx"),
        ("simple_pdf", fx.simple_pdf, "a.pdf"),
        ("sidebar_right", fx.sidebar_right_pdf, "a.pdf"),
    ],
)
def test_layout_fixtures(name: str, data, fname: str) -> None:  # type: ignore[no-untyped-def]
    doc = parse_resume(data(), fname, None)
    m = build_resume_model(doc)
    check_invariants(doc, m)
    assert m.coverage >= 0.9
    assert m.experience and all(e.dates for e in m.experience)


def test_sidebar_entries() -> None:
    m = build_resume_model(parse_resume(fx.sidebar_docx(), "a.docx", None))
    assert entries(m)[0][:3] == ("Backend Engineer", "Acme Corp", "Jan 2018 - Present")


def test_golden_corpus_coverage() -> None:
    from golden_support import case_ids, load_resume

    for case in case_ids():
        doc = load_resume(case)
        m = build_resume_model(doc)
        check_invariants(doc, m)
        assert m.coverage >= 0.9, case
        assert m.experience, case


def test_perf_1500_words() -> None:
    import os
    import time

    body = en.RESUME_BULLETS.split("EXPERIENCE")[1].split("EDUCATION")[0]
    text = en.RESUME_BULLETS.replace(body, "\n" + body * 40)
    doc = parse(text)
    assert doc.word_count >= 1500
    build_resume_model(doc)  # warm caches
    t0 = time.perf_counter()
    build_resume_model(doc)
    budget = 0.5 if os.environ.get("CI") else 0.2
    assert time.perf_counter() - t0 < budget
