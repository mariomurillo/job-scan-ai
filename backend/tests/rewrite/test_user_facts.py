"""Validation rules of user-confirmed facts (plan 16c2): one test per rule."""
# ruff: noqa: E501

import pytest
from uf_helpers import BASE, EID, JOB, MODEL, NOW, STMT, fin

from app.errors import AppError
from app.rewrite.user_facts import validate_fact


def err(inp, existing=()):  # type: ignore[no-untyped-def]
    with pytest.raises(AppError) as e:
        validate_fact(inp, BASE.draft, MODEL, JOB, list(existing), NOW)
    return e.value


def test_valid_bullet_and_skills_and_alias() -> None:
    f = validate_fact(fin(), BASE.draft, MODEL, JOB, [], NOW)
    assert f.id == "u1" and not f.has_number
    s = validate_fact(
        fin(target="skills", statement=None, canonical="aws"), BASE.draft, MODEL, JOB, [f], NOW
    )
    assert s.id == "u2"
    alias = fin(canonical="aws", statement="Deployed services on Amazon Web Services for the team.")
    assert (
        validate_fact(alias, BASE.draft, MODEL, JOB, [], NOW).canonical == "aws"
    )  # alias accepted


def test_numbers_allowed_and_flagged() -> None:
    f = validate_fact(fin(statement=STMT.replace("platform team", "12 platform teams")),
                      BASE.draft, MODEL, JOB, [], NOW)  # fmt: skip
    assert f.has_number


@pytest.mark.parametrize(
    ("kw", "code", "status"),
    [
        ({"attested": False}, "fact_not_attested", 422),
        ({"canonical": "python"}, "fact_unknown_skill", 422),
        ({"entry_ids": ["e999"]}, "entry_not_found", 404),
        (
            {"statement": "Wrote infrastructure code for the platform team every week."},
            "fact_without_keyword",
            422,
        ),
        (
            {"statement": "Provisioned Terraform infrastructure for the platform team in 2021."},
            "fact_not_allowed",
            422,
        ),
        (
            {"statement": "Provisioned Terraform infrastructure after finishing my MBA program."},
            "fact_not_allowed",
            422,
        ),
        (
            {"statement": "Reach me about Terraform at someone@example.com for the platform team."},
            "fact_not_allowed",
            422,
        ),
        (
            {"statement": "Provisioned Terraform and AWS infrastructure for the platform team."},
            "fact_extra_skill",
            422,
        ),
        (
            {"statement": "Provisioned Terraform infrastructure for Zebulon Industries platform."},
            "fact_new_entity",
            422,
        ),
        (
            {
                "statement": "Provisioned Terraform infrastructure. Then wrote more notes for the team."
            },
            "fact_format",
            422,
        ),
        ({"statement": "Terraform."}, "fact_format", 422),
        (
            {"statement": "Provisioned Terraform infrastructure\nfor the platform team weekly."},
            "fact_format",
            422,
        ),
        (
            {"statement": "Provisioned Terraform \u200binfrastructure for the platform team."},
            "fact_format",
            422,
        ),
        ({"statement": None}, "validation_error", 422),
    ],
)
def test_rejections(kw, code, status) -> None:  # type: ignore[no-untyped-def]
    e = err(fin(**kw))
    assert e.code == code and e.status == status


def test_language_gate() -> None:
    e = err(
        fin(
            statement="\u7528 Terraform \u7ba1\u7406\u4e91\u57fa\u7840\u8bbe\u65bd\u7684\u5e73\u53f0\u56e2\u961f\u5de5\u4f5c"
        )
    )
    assert e.code == "fact_language"


def test_duplicate_and_limit() -> None:
    f = validate_fact(fin(), BASE.draft, MODEL, JOB, [], NOW)
    e = err(fin(), [f])
    assert e.code == "fact_duplicate" and e.status == 409
    many = [f.model_copy(update={"id": f"u{n}", "canonical": f"x{n}"}) for n in range(10)]
    assert err(fin(target="skills", statement=None, canonical="aws"), many).code == "fact_limit"


def test_extra_forbidden() -> None:
    with pytest.raises(ValueError):
        fin(rogue=1)
    assert EID


def test_confirmed_skill_gives_duplicate_not_unknown() -> None:
    f = validate_fact(fin(), BASE.draft, MODEL, JOB, [], NOW)
    no_gap = BASE.draft.model_copy(update={"gaps": [], "implied": []})
    with pytest.raises(AppError) as e:
        validate_fact(fin(), no_gap, MODEL, JOB, [f], NOW)
    assert e.value.code == "fact_duplicate"


def test_non_taxonomy_gap_is_unknown_skill() -> None:
    from app.schemas import Gap

    g = Gap(canonical="job_title", display="Job title", category="other", importance=0.1,
            suggestion="")  # fmt: skip
    draft = BASE.draft.model_copy(update={"gaps": [g]})
    with pytest.raises(AppError) as e:
        validate_fact(fin(canonical="job_title"), draft, MODEL, JOB, [], NOW)
    assert e.value.code == "fact_unknown_skill"
