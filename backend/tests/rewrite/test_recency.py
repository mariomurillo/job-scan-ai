"""Plan 19c: recency_ids with promoted entries (synthetic data only)."""

from promote_helpers import HEAD, doc

from app.rewrite import build_resume_model
from app.rewrite.recency import recency_ids
from app.schemas import ResumeModel

OLD = "EXPERIENCE\nSenior Engineer, Acme Corp | 2018 - 2021\n- Built APIs\n- Ran on-call\n"
OLDER = "Engineer, Initech LLC | 2014 - 2017\n- Wrote tests\n- Fixed bugs\n\n"
SK = "Skills\nPython, Java\n\n"
CURRENT = "Senior Software Engineer, Globex Inc | Jan 2022 - Present\n- Led the platform team\n"


def _m(text: str) -> ResumeModel:
    return build_resume_model(doc(text))


def test_no_promoted_is_list_order() -> None:
    m = _m(HEAD + OLD + "Engineer, Initech LLC | 2014 - 2017\n- Wrote tests\n\n")
    assert recency_ids(m) == [e.id for e in m.experience]


def test_current_promoted_at_end_goes_first() -> None:
    m = _m(HEAD + OLD + OLDER + SK + "Additional Information\n" + CURRENT)
    assert [e.id for e in m.experience] == ["e1", "e2", "p1"]
    assert recency_ids(m) == ["p1", "e1", "e2"]
    assert [e.id for e in m.experience] == ["e1", "e2", "p1"]  # model untouched


def test_old_promoted_goes_last() -> None:
    old = "Analyst, Hooli Co | 2005 - 2007\n- Counted things\n"
    m = _m(HEAD + OLD + OLDER + SK + "Additional Information\n" + old)
    assert recency_ids(m) == ["e1", "e2", "p1"]


def test_middle_promoted_inserted_before_older() -> None:
    mid = "Engineer, Hooli Co | 2018 - 2019\n- Counted things\n"
    m = _m(HEAD + OLD + OLDER + SK + "Additional Information\n" + mid)
    assert recency_ids(m) == ["e1", "p1", "e2"]


def test_undated_promoted_goes_last() -> None:
    m = _m(HEAD + OLD + OLDER + SK + "Additional Information\n" + CURRENT)
    p = m.experience[-1]
    p.dates = None
    assert recency_ids(m) == ["e1", "e2", "p1"]


def test_undated_unpromoted_never_insertion_point() -> None:
    m = _m(HEAD + OLD + OLDER + SK + "Additional Information\n" + CURRENT)
    m.experience[0].dates = None
    assert recency_ids(m) == ["e1", "p1", "e2"]
