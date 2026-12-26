"""Plan 18b2: validate_fact error table, in order (synthetic data only)."""

import pytest
from ai_job_helpers import build

from app.errors import AppError
from app.rewrite.user_facts import validate_fact
from app.schemas import UserFactIn

DOC, MODEL, JOB, BASE = build()
E1 = MODEL.experience[0].id
NOW = "2026-01-01T00:00:00Z"
TF = "Provisioned cloud infrastructure with Terraform for the platform team."
JPA = "Tuned the JPA/Hibernate mappings of the platform team services."


def fin(**kw: object) -> UserFactIn:
    d: dict[str, object] = {"canonical": "terraform", "target": "bullet", "entry_ids": [E1],
                            "statement": TF, "attested": True}  # fmt: skip
    d.update(kw)
    return UserFactIn.model_validate(d)


def run(inp: UserFactIn, existing=(), base=BASE, limit: int = 10):  # type: ignore[no-untyped-def]
    return validate_fact(inp, base, MODEL, JOB, list(existing), NOW, limit)


def err(inp: UserFactIn, existing=(), **kw):  # type: ignore[no-untyped-def]
    with pytest.raises(AppError) as e:
        run(inp, existing, **kw)
    return e.value


NO_SECTION = BASE.model_copy(update={"items": [i for i in BASE.items if i.role != "skill"]})
CASES = [
    (dict(attested=False), {}, "fact_not_attested", 422, "attested", None),
    (dict(canonical="python"), {}, "fact_unknown_skill", 422, "canonical", None),
    (
        dict(canonical="stakeholder communication", target="skills", statement=None),
        {},
        "fact_target_not_allowed",
        422,
        "target",
        {"allowed": ["bullet"]},
    ),
    (
        dict(target="skills", statement=None),
        {"base": NO_SECTION},
        "fact_no_skills_section",
        422,
        "target",
        {"allowed": ["bullet"]},
    ),
    (dict(entry_ids=[]), {}, "fact_entry_required", 422, "entry_ids", None),
    (dict(entry_ids=[E1, E1]), {}, "fact_entry_count", 422, "entry_ids", {"max": 1}),
    (
        dict(target="skills", statement=None, entry_ids=["a", "b", "c", "d"]),
        {},
        "fact_entry_count",
        422,
        "entry_ids",
        {"max": 3},
    ),
    (dict(entry_ids=["zz"]), {}, "entry_not_found", 404, "entry_ids", {"entry_id": "zz"}),
    (dict(statement="  "), {}, "validation_error", 422, "statement", None),
    (dict(target="skills", statement="x"), {}, "validation_error", 422, "statement", None),
    (
        dict(statement="Worked on the platform team for the services."),
        {},
        "fact_without_keyword",
        422,
        "statement",
        None,
    ),
]


@pytest.mark.parametrize("kw,extra,code,status,field,details", CASES)
def test_error_table(kw, extra, code, status, field, details) -> None:  # type: ignore[no-untyped-def]
    e = err(fin(**kw), **extra)
    assert (e.code, e.status, e.field) == (code, status, field)
    assert details is None or e.details == details


def test_duplicate_and_limit_rows() -> None:
    f = run(fin())
    e = err(fin(target="skills", statement=None), [f])
    assert (e.code, e.status, e.field) == ("fact_duplicate", 409, "canonical")
    e = err(fin(canonical="aws", target="skills", statement=None), [f], limit=1)
    assert e.code == "fact_limit" and e.details == {"current": 1, "hard_max": 50}


def test_extra_skill_details() -> None:
    e = err(fin(statement="Provisioned AWS with Terraform for the platform team."))
    assert e.code == "fact_extra_skill" and e.details == {"skills": ["AWS"]}


def test_first_failure_wins() -> None:
    e = err(fin(attested=False, canonical="python", entry_ids=[]))
    assert e.code == "fact_not_attested"
    e = err(fin(canonical="python", entry_ids=[]))
    assert e.code == "fact_unknown_skill"


def test_experience_required_for_skills_and_stored_in_order() -> None:
    assert err(fin(target="skills", statement=None, entry_ids=[])).code == "fact_entry_required"
    f = run(fin(target="skills", statement=None, entry_ids=[E1]))
    assert f.entry_ids == [E1] and f.display == "Terraform" and not f.needs_entry
    assert len(f.entry_fps) == 1 and f.statement is None


def test_ai_skill_bullet_and_skills_flows() -> None:
    b = run(fin(canonical="jpa/hibernate", statement=JPA))
    assert b.display == "JPA/Hibernate" and b.statement == JPA
    s = run(fin(canonical="query optimization", target="skills", statement=None))
    assert s.display == "query optimization" and s.entry_ids == [E1]
    e = err(fin(canonical="jpa/hibernate", statement="Tuned the JPA mappings of the services."))
    assert e.code == "fact_without_keyword"
    assert run(
        fin(
            canonical="stakeholder communication",
            statement="Led stakeholder communication for the platform team services.",
        )
    )


def test_other_word_of_the_jd_is_accepted_and_no_pii_in_logs(caplog) -> None:  # type: ignore[no-untyped-def]
    caplog.set_level("DEBUG")
    run(fin(statement="Provisioned cloud infrastructure with Terraform for the platform team."))
    assert TF not in caplog.text
