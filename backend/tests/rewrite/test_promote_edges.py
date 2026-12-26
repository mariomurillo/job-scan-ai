"""Plan 19d: edge paths of the promotion detector (synthetic text only)."""

import pytest
from corpus.resumes_promoted_neg import BASE
from promote_corpus_helpers import model_of
from promote_helpers import doc

from app.rewrite import promote
from app.rewrite.promote import find_promotions

JOB = "Senior Software Engineer, Globex Inc | Jan 2022 - Present\n- Led the platform team\n"


@pytest.mark.parametrize("heading", ["HOBBIES AND INTERESTS", "REFERENCES", "VOLUNTEER WORK"])
def test_denied_unknown_heading_is_never_promoted_and_not_reported(heading: str) -> None:
    d = doc(BASE + f"{heading}\n{JOB}")
    p = find_promotions(d)
    assert p.zones == () and "promote_skip_no_bullets" not in p.skipped


def test_empty_unknown_section_is_ignored() -> None:
    _, m = model_of("txt", BASE + "ADDITIONAL INFORMATION\n\n\n")
    assert not any(e.promoted for e in m.experience)


def test_detector_never_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(_doc: object) -> None:
        raise RuntimeError("x")

    monkeypatch.setattr(promote, "_find", boom)
    assert find_promotions(doc(BASE)).zones == ()
