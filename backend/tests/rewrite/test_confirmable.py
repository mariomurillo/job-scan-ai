"""Plan 18b: which skills can be confirmed and where (synthetic data only)."""

from ai_job_helpers import build

from app.nlp.taxonomy import load_taxonomy
from app.rewrite.confirmable import allowed_targets, is_confirmable, safe_display
from app.schemas import ResumeDraft

DOC, MODEL, JOB, BASE = build()
CONFIRMABLE = {
    "aws", "terraform", "s3", "java", "jpa/hibernate", "query optimization",
    "code-quality practices", "cross-functional alignment", "stakeholder communication",
}  # fmt: skip


def at(c: str, confirmed=(), base: ResumeDraft = BASE, model=MODEL):  # type: ignore[no-untyped-def]
    return allowed_targets(c, JOB, base, model, confirmed)


def test_exactly_nine_confirmable() -> None:
    got = {s.canonical for s in JOB.skills if is_confirmable(s.canonical, JOB, BASE, MODEL, [])}
    assert got == CONFIRMABLE


def test_hard_both_soft_bullet_only() -> None:
    assert at("terraform") == ["skills", "bullet"] and at("jpa/hibernate") == ["skills", "bullet"]
    assert at("stakeholder communication") == ["bullet"]
    assert at("cross-functional alignment") == ["bullet"]


def test_implied_still_confirmable_and_negatives() -> None:
    assert "java" in {i.canonical for i in BASE.implied} and at("java")
    assert at("terraform", ["terraform"]) == [] and at("nope") == [] and at("job_title") == []
    assert at("python") == []  # present in the resume: not a gap


def test_other_is_never_confirmable() -> None:
    other = JOB.model_copy(deep=True)
    for s in other.skills:
        if s.canonical == "terraform":
            s.category = "other"
    assert allowed_targets("terraform", other, BASE, MODEL, []) == []


def test_excluded_skill_is_not_a_gap() -> None:
    gaps = BASE.gaps[:]
    base = BASE.model_copy(update={"gaps": [g for g in gaps if g.canonical != "aws"]})
    assert at("aws", base=base) == []


def test_no_skills_section_and_no_experience() -> None:
    items = [i for i in BASE.items if i.role != "skill"]
    base = BASE.model_copy(update={"items": items})
    assert at("terraform", base=base) == ["bullet"]
    assert at("stakeholder communication", base=base) == ["bullet"]
    empty = MODEL.model_copy(update={"experience": []})
    assert at("terraform", model=empty) == []


def test_is_confirmable_matches_allowed_targets() -> None:
    for s in JOB.skills:
        c = s.canonical
        assert is_confirmable(c, JOB, BASE, MODEL, []) == bool(at(c))


def test_every_taxonomy_display_is_safe() -> None:
    tax = load_taxonomy()
    sk = next(s for s in JOB.skills if s.canonical == "terraform")
    for c, e in tax.skills.items():
        assert safe_display(sk.model_copy(update={"canonical": c, "display": e.display}), JOB)
