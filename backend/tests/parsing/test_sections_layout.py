"""Plan 16a B1-B5: heading recognition and implicit summary."""

import pytest

from app.parsing.sections import split_sections

BODY = "Engineer, Acme, 2019 - 2023\nBuilt things.\n"


def _kinds(text: str, big: frozenset[str] = frozenset()) -> list[tuple[str, str | None]]:
    return [(s.kind, s.heading) for s in split_sections(text, big)]


@pytest.mark.parametrize(
    "heading,kind",
    [
        ("\u25cf AWARDS", "other"),
        ("\u25a0 SKILLS", "skills"),
        ("\u2014 EDUCATION \u2014", "education"),
        ("(cid:127) AWARDS", "other"),
        ("l AWARDS", "other"),
        ("\u2022 Work Experience", "experience"),
    ],
)
def test_b1_ornamented_headings(heading: str, kind: str) -> None:
    sections = _kinds(f"Jane Doe\njane@example.com\n\n{heading}\n{BODY}")
    assert sections[-1][0] == kind


@pytest.mark.parametrize(
    "heading,kind",
    [
        ("Awards", "other"),
        ("Honors", "other"),
        ("Languages", "other"),
        ("Publications", "other"),
        ("Volunteer Experience", "other"),
        ("Work", "experience"),
        ("Career Summary", "summary"),
        ("Summary of Qualifications", "summary"),
        ("Tech Stack", "skills"),
        ("Tools", "skills"),
    ],
)
def test_b3_english_variants(heading: str, kind: str) -> None:
    sections = _kinds(f"Jane Doe\njane@example.com\n\n{heading}\n{BODY}")
    assert sections[-1][0] == kind


def test_b2_typographic_heading_not_uppercase() -> None:
    text = f"Jane Doe\njane@example.com\n\nCommunity Leadership\n{BODY}"
    assert _kinds(text)[-1][0] == "contact"
    assert _kinds(text, frozenset({"Community Leadership"}))[-1] == (
        "other",
        "Community Leadership",
    )
    # Bold-sized lines with digits or commas are never headings (job title lines).
    text = f"Jane Doe\njane@example.com\n\nEngineer, Acme\n{BODY}"
    assert _kinds(text, frozenset({"Engineer, Acme"}))[-1][0] == "contact"


def test_b4_implicit_summary() -> None:
    prose = (
        "Backend engineer with eight years of experience building payment services.\n"
        "Focused on reliability, clear APIs and mentoring junior developers.\n"
        "Enjoys simple designs and writing thorough documentation for every team.\n"
    )
    kinds = _kinds(f"Jane Doe\njane@example.com | Austin\n{prose}\nEXPERIENCE\n{BODY}")
    assert kinds[0] == ("contact", None)
    assert kinds[1] == ("summary", None)


def test_b4_short_or_unterminated_paragraph_is_not_summary() -> None:
    short = "Backend engineer with eight years of experience.\n"
    assert ("summary", None) not in _kinds(
        f"Jane Doe\njane@example.com\n{short}\nEXPERIENCE\n{BODY}"
    )
    no_period = "word " * 30 + "\n"
    assert ("summary", None) not in _kinds(
        f"Jane Doe\njane@example.com\n{no_period}\nEXPERIENCE\n{BODY}"
    )


def test_b5_heading_must_fill_the_line() -> None:
    for line in ("Experience with Python and SQL", "SKILLS Python SQL Excel", "Education: B.S."):
        kinds = _kinds(f"Jane Doe\njane@example.com\n\n{line}\n{BODY}")
        assert all(k == "contact" for k, _ in kinds), line
