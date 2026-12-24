import sys
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

sys.path.insert(0, str(Path(__file__).parent))
import samples_en as en  # noqa: E402

from app.parsing import parse_resume  # noqa: E402
from app.rewrite import build_resume_model  # noqa: E402
from app.rewrite.facts import extract_facts  # noqa: E402
from app.schemas import ParsedDocument  # noqa: E402


def test_numbers_dates_degrees() -> None:
    f = extract_facts(
        "Cut cost 35% and $2M, 10k users, 3 years. B.S. Statistics 2018. Jan 2020 - Present"
    )
    assert {"35%", "$2m", "10k", "3 years"} <= set(f.numbers)
    assert "2018" not in f.numbers
    assert {"2018", "2020-01", "present"} <= set(f.dates)
    assert "bachelor" in f.degrees


def test_proper_nouns_and_tokens() -> None:
    f = extract_facts("Worked at Acme Corp with Python. See https://example.com/x")
    assert "Acme Corp" in f.proper_nouns
    assert "https://example.com/x" in f.proper_nouns
    assert "work" in f.tokens


def test_skills_have_spans() -> None:
    m = build_resume_model(parse_resume(None, None, en.RESUME_BULLETS))
    ids = m.facts.skills["python"]
    assert ids and all(i in m.spans for i in ids)
    assert any(m.spans[i].kind == "skill_item" for i in ids)
    for i in ids:
        sp = m.spans[i]
        assert "python" in sp.text.lower()


def test_facts_sorted_and_deterministic() -> None:
    a = extract_facts(en.RESUME_BULLETS)
    assert a == extract_facts(en.RESUME_BULLETS)
    assert a.numbers == sorted(a.numbers) and a.tokens == sorted(a.tokens)


_LINE = st.text(
    alphabet=st.sampled_from(list("abcdefgXYZ ,.-|@0123456789%\u2022")), min_size=0, max_size=60
)
_HEAD = st.sampled_from(["", "EXPERIENCE", "SKILLS", "SUMMARY", "EDUCATION", "PROJECTS", "AWARDS"])


@settings(max_examples=150, deadline=None)
@given(st.lists(st.tuples(_HEAD, st.lists(_LINE, max_size=6)), max_size=6))
def test_spans_property(blocks: list[tuple[str, list[str]]]) -> None:
    parts: list[str] = []
    for head, lines in blocks:
        parts += ([head] if head else []) + lines + [""]
    text = "\n".join(parts).strip("\n")
    if not text.strip():
        return
    from app.parsing.sections import split_sections

    doc = ParsedDocument(
        source_type="text",
        text=text,
        word_count=len(text.split()),
        sections=split_sections(text),
    )
    m = build_resume_model(doc)
    spans = sorted(m.spans.values(), key=lambda s: s.start)
    for s in spans:
        assert 0 <= s.start < s.end <= len(text) and text[s.start : s.end] == s.text
    for a, b in zip(spans, spans[1:], strict=False):
        assert a.end <= b.start
    assert 0.0 <= m.coverage <= 1.0
    referenced = (
        m.header + m.summary + m.skills + m.education + m.certifications + m.projects + m.unassigned
    )
    assert all(i in m.spans for i in referenced)
