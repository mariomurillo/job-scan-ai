"""Plan 18b2: overlaps (longest match), proper names of AI skills, entry_ids fuzz."""

import pytest
from ai_job_helpers import JD_AI, build

from app.errors import AppError
from app.rewrite.fact_skills import mentions, other_missing_skills
from app.rewrite.user_facts import validate_fact
from app.schemas import UserFactIn

JD = JD_AI + " Acme Flow, optimization, Hibernate, quality practices, query tuning."
EXTRA = [("optimization", "hard"), ("Hibernate", "hard"), ("quality practices", "hard"),
         ("Acme Flow", "hard")]  # fmt: skip
DOC, MODEL, JOB, BASE = build(EXTRA, JD)
E1 = MODEL.experience[0].id


def sk(c: str):  # type: ignore[no-untyped-def]
    return next(s for s in JOB.skills if s.canonical == c)


def fin(c: str, st: str | None, target: str = "bullet", ids=None) -> UserFactIn:  # type: ignore[no-untyped-def]
    return UserFactIn.model_validate({"canonical": c, "target": target, "attested": True,
                                      "entry_ids": ids if ids is not None else [E1],
                                      "statement": st})  # fmt: skip


def val(inp: UserFactIn):  # type: ignore[no-untyped-def]
    return validate_fact(inp, BASE, MODEL, JOB, [], "2026-01-01T00:00:00Z")


@pytest.mark.parametrize("c,st", [
    ("query optimization", "Applied query optimization to the platform team database services."),
    ("jpa/hibernate", "Tuned the JPA/Hibernate mappings of the platform team services."),
    ("code-quality practices", "Promoted code-quality practices across the platform team."),
])  # fmt: skip
def test_longest_match_hides_inner_skill(c: str, st: str) -> None:
    assert mentions(st, sk(c)) and other_missing_skills(st, sk(c), JOB, MODEL) == []
    assert val(fin(c, st)).canonical == c


def test_inner_alone_does_not_confirm_the_compound() -> None:
    st = "Tuned the Hibernate mappings of the platform team services."
    assert not mentions(st, sk("jpa/hibernate"))
    assert other_missing_skills(st, sk("jpa/hibernate"), JOB, MODEL) == ["Hibernate"]


def test_other_ai_skill_in_lowercase_is_extra() -> None:
    st = "Provisioned Terraform and query optimization for the platform team."
    with pytest.raises(AppError) as e:
        val(fin("terraform", st))
    assert e.value.code == "fact_extra_skill"
    assert e.value.details == {"skills": ["query optimization"]}


def test_other_category_word_is_accepted() -> None:
    job = JOB.model_copy(deep=True)
    for s in job.skills:
        if s.canonical == "optim":
            s.category = "other"
    st = "Provisioned Terraform with optimization for the platform team."
    assert other_missing_skills(st, sk("terraform"), job, MODEL) == []


def test_ai_proper_name_is_allowed_others_are_not() -> None:
    ok = val(fin("acme flow", "Built delivery pipelines with Acme Flow for the platform team."))
    assert ok.display == "Acme Flow"
    with pytest.raises(AppError) as e:
        val(fin("acme flow", "Built Acme Flow pipelines with Zenith for the platform team."))
    assert e.value.code == "fact_new_entity"


@pytest.mark.parametrize("ids", [[], ["a", "b", "c", "d"], [E1, E1], ["s1"], [""],
                                 [str(i) for i in range(1000)], ["x" * 10_000]])  # fmt: skip
@pytest.mark.parametrize("target", ["skills", "bullet"])
def test_entry_ids_fuzz_always_apperror(ids: list[str], target: str) -> None:
    st = None if target == "skills" else "Provisioned Terraform for the platform team services."
    with pytest.raises(AppError):
        val(fin("terraform", st, target, ids))


def test_returned_facts_keep_invariants() -> None:
    for t in ("skills", "bullet"):
        st = None if t == "skills" else "Provisioned Terraform for the platform team services."
        f = val(fin("terraform", st, t))
        assert 1 <= len(f.entry_ids) <= 3 and len(f.entry_fps) == len(f.entry_ids) and f.display
