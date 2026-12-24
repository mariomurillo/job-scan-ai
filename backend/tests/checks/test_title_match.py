import check_helpers as h
import pytest

from app.checks.search_match import job_title_match
from app.scoring import compute_match_rate
from app.scoring.weights import TITLE_CHECK_ID, TITLE_MATCH_SCORES

ALT = "Senior / Lead Backend Java Engineer"


def run(title: str, cv: str) -> tuple[str, str]:
    r = job_title_match(h.doc(cv), h.job(job_title=title))
    return r.status, r.details["match"]


@pytest.mark.parametrize(
    "cv,expected",
    [
        ("Senior Backend Java Engineer", ("pass", "exact")),  # C1
        ("Lead Backend Java Engineer", ("pass", "exact")),
        ("Backend Java Engineer", ("warn", "normalized")),  # C2
        ("Backend Developer", ("warn", "normalized")),
        ("Back-end Engineer", ("warn", "normalized")),
        ("Pastry chef", ("fail", "none")),
    ],
)
def test_alternatives_and_normalized(cv, expected):
    assert run(ALT, cv) == expected


def test_partial_sixty_percent_of_content_words():
    # 3 of 4 content words on one line, no role-heading structure needed
    r = run("Cloud Data Platform Architect", "Cloud Data Platform lead")
    assert r == ("warn", "partial")
    assert run("Cloud Data Platform Architect", "Cloud notes\nData notes")[1] == "none"


@pytest.mark.parametrize(
    "title,cv",
    [
        ("Sr. Software Eng. (Remote) - Berlin", "Senior Software Engineer"),  # C4
        ("Software Engineer (m/f/d)", "Software Engineer"),
        ("Software Engineer | Acme @ Remote", "Software Engineer"),
        ("UI/UX Designer", "UI/UX Designer"),
        ("Jr Dev", "Junior Developer"),
        ("Eng Mgr", "Engineer Manager"),
    ],
)
def test_cleaning_and_abbreviations(title, cv):
    assert run(title, cv)[0] in ("pass", "warn")


def test_scores_table_and_fallback():
    assert TITLE_MATCH_SCORES == {"exact": 1.0, "normalized": 0.8, "partial": 0.5, "none": 0.0}
    from app.schemas import CheckResult

    def title_check(status, **details):
        return CheckResult(
            id=TITLE_CHECK_ID,
            title="t",
            group="searchability",
            status=status,
            message="m",
            affects_score=True,
            details=details,
        )

    def rate(chk):
        _, _, bd = compute_match_rate([], [chk], h.job())
        return next(c for c in bd.components if c.key == "job_title").score

    assert rate(title_check("warn", match="normalized")) == 0.8
    assert rate(title_check("warn", match="partial")) == 0.5
    assert rate(title_check("pass")) == 1.0  # saved report without details.match
    assert rate(title_check("warn")) == 0.5
