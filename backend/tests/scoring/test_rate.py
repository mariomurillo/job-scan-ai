import pytest

from app.scoring import compute_match_rate
from app.scoring.rate import band_for

from .helpers import chk, job, sm

TITLE = "searchability.job_title_match"
EDU = "searchability.education_match"


def example(excl_b: bool = False):  # type: ignore[no-untyped-def]
    return [
        sm("a", "hard", 1.0, 1.0),
        sm("b", "hard", 0.8, 0.0, excluded=excl_b),
        sm("c", "hard", 0.6, 0.8333),
        sm("s", "soft", 1.0, 0.75),
        sm("o", "other", 1.0, 0.60),
    ]


def test_full_example() -> None:
    rate, band, bd = compute_match_rate(example(), [chk(TITLE, "fail")], job())
    assert (rate, band) == (54, "medium")
    assert [c.key for c in bd.components] == [
        "hard_skills",
        "job_title",
        "education",
        "soft_skills",
        "other_keywords",
    ]
    assert not bd.components[2].applicable and bd.components[2].score == 0.0


def test_exclusion_example() -> None:
    rate, _, _ = compute_match_rate(example(True), [chk(TITLE, "fail")], job())
    assert rate == 71


def test_only_hard_full() -> None:
    assert compute_match_rate([sm("a", "hard", 1.0, 1.0)], [], job())[:2] == (100, "high")


def test_education() -> None:
    skills = [sm("a", "hard", 1.0, 1.0)]
    checks = [chk(EDU, "fail")]
    r_master, _, bd = compute_match_rate(skills, checks, job("master"))
    assert bd.components[2].applicable and r_master < 100
    _, _, bd2 = compute_match_rate(skills, checks, job("none"))
    assert not bd2.components[2].applicable


def test_title_info_not_applicable() -> None:
    _, _, bd = compute_match_rate([sm("a", "hard", 1.0, 1.0)], [chk(TITLE, "info")], job())
    assert not bd.components[1].applicable


def test_empty() -> None:
    assert compute_match_rate([], [], job())[:2] == (0, "low")


@pytest.mark.parametrize("r,b", [(49, "low"), (50, "medium"), (74, "medium"), (75, "high")])
def test_bands(r: int, b: str) -> None:
    assert band_for(r) == b


def test_rounding_half_up() -> None:
    # hard 0.745 alone -> 74.5 -> 75
    rate, _, _ = compute_match_rate([sm("a", "hard", 1.0, 0.745)], [], job())
    assert rate == 75


def test_order_independent() -> None:
    cs = [chk(TITLE, "warn"), chk("recruiter.x", "fail")]
    a = compute_match_rate(example(), cs, job())
    b = compute_match_rate(example(), cs[::-1], job())
    assert a == b
    assert compute_match_rate(example(), [chk(TITLE, "warn")], job())[0] == a[0]
