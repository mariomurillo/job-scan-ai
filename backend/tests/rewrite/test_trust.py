import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "parsing"))
import make_fixtures as fx  # noqa: E402
import samples_en as en  # noqa: E402
import samples_lang as lang  # noqa: E402

from app.parsing import parse_resume  # noqa: E402
from app.rewrite import assess_trust, build_resume_model  # noqa: E402
from app.schemas import ParsedDocument, Section  # noqa: E402


def trust(doc: ParsedDocument):  # type: ignore[no-untyped-def]
    return assess_trust(doc, build_resume_model(doc))


def codes(rep) -> set[str]:  # type: ignore[no-untyped-def]
    return {b.code for b in rep.blockers}


def test_good_resumes_ok() -> None:
    for text in (en.RESUME_BULLETS, en.RESUME_TITLE_BELOW, en.RESUME_PARAGRAPHS):
        rep = trust(parse_resume(None, None, text))
        assert rep.ok and rep.coverage >= 0.9, rep


def test_golden_corpus_ok() -> None:
    from golden_support import case_ids, load_resume

    for case in case_ids():
        assert trust(load_resume(case)).ok, case


def test_layout_fixtures_ok() -> None:
    for data, name in (
        (fx.sidebar_pdf(), "a.pdf"),
        (fx.sidebar_docx(), "a.docx"),
        (fx.sidebar_right_pdf(), "a.pdf"),
    ):
        assert trust(parse_resume(data, name, None)).ok, name


def test_no_experience_blocks() -> None:
    rep = trust(parse_resume(None, None, en.RESUME_NO_EXPERIENCE))
    assert not rep.ok and "no_experience_section" in codes(rep)


def test_short_text_blocks() -> None:
    doc = ParsedDocument(source_type="text", text=en.SHORT_TEXT, word_count=7)
    rep = trust(doc)
    assert not rep.ok and "resume_too_short" in codes(rep)


def test_scanned_warning_blocks() -> None:
    doc = parse_resume(None, None, en.RESUME_BULLETS)
    doc.warnings.append("low_text_density")
    assert "scanned_or_low_text" in codes(trust(doc))


def test_column_order_uncertain_blocks() -> None:
    doc = parse_resume(None, None, en.RESUME_BULLETS)
    doc.warnings.append("column_order_uncertain")
    assert codes(trust(doc)) == {"column_order_uncertain"}


def test_multi_column_alone_does_not_block() -> None:
    doc = parse_resume(None, None, en.RESUME_BULLETS)
    doc.warnings.append("multi_column_layout")
    assert trust(doc).ok


def test_pre_16a_skills_swallowed_experience() -> None:
    skills = "\n".join(
        f"Company {n}, Engineer, 20{10 + n} - 20{11 + n}. Built services for the team."
        for n in range(40)
    )
    text = "Alex Sample\nalex@example.com\n\nSKILLS\n" + skills
    doc = ParsedDocument(
        source_type="pdf",
        text=text,
        word_count=len(text.split()),
        sections=[
            Section(kind="contact", heading=None, start=0, end=text.index("SKILLS")),
            Section(kind="skills", heading="SKILLS", start=text.index("SKILLS"), end=len(text)),
        ],
    )
    assert {"no_experience_section", "experience_in_wrong_section"} <= codes(trust(doc))


def test_non_english_blocks() -> None:
    for key in ("es", "fr", "de", "es_tech"):
        text = lang.NON_ENGLISH[key] * 3 + "\n" + en.RESUME_BULLETS.split("EXPERIENCE")[1]
        rep = trust(parse_resume(None, None, text))
        assert "unsupported_language" in codes(rep), key


def test_unclear_entries_warn() -> None:
    text = en.RESUME_BULLETS.replace(
        "Senior Backend Engineer, Orbit Systems,", "Orbit Systems"
    ).replace("Backend Developer, Lumen Works,", "Lumen Works")
    rep = trust(parse_resume(None, None, text))
    assert "entry_fields_unclear" in {w.code for w in rep.warnings}


def test_does_not_raise_on_empty_sections() -> None:
    doc = ParsedDocument(source_type="text", text="x", word_count=1)
    assert not trust(doc).ok
