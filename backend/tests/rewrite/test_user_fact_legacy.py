"""Loading 16c2 user facts (single entry_id, no fingerprint). Synthetic data."""

import pytest
from pydantic import ValidationError

from app.rewrite.user_items import fact_text
from app.schemas import UserFact, UserFactIn

BASE = {"id": "u1", "created_at": "2026-01-01T00:00:00Z", "canonical": "terraform",
        "attested": True, "has_number": False}  # fmt: skip


def load(**kw: object) -> UserFact:
    return UserFact.model_validate({**BASE, **kw})


def test_legacy_bullet_entry_id() -> None:
    f = load(target="bullet", entry_id="e1", statement="Did a thing.")
    assert f.entry_ids == ["e1"] and not f.needs_entry
    assert f.display == "" and f.entry_fps == []


def test_legacy_skills_null_or_missing_needs_entry() -> None:
    for extra in ({"entry_id": None}, {}, {"entry_id": ""}):
        f = load(target="skills", **extra)
        assert f.entry_ids == [] and f.needs_entry


def test_both_keys_keeps_entry_ids() -> None:
    f = load(target="skills", entry_id="e1", entry_ids=["e2"])
    assert f.entry_ids == ["e2"] and not f.needs_entry


def test_unknown_key_rejected() -> None:
    with pytest.raises(ValidationError):
        load(target="skills", entry_id=None, bogus=1)


def test_empty_list_skills_new_style_not_flagged() -> None:
    assert not load(target="skills", entry_ids=[]).needs_entry


def test_round_trip() -> None:
    for f in (load(target="skills", entry_id=None), load(target="bullet", entry_id="e1")):
        assert UserFact.model_validate(f.model_dump()) == f


def test_old_key_rejected_on_input() -> None:
    with pytest.raises(ValidationError):
        UserFactIn.model_validate(
            {"canonical": "aws", "target": "skills", "entry_id": None, "attested": True}
        )


def test_fact_text_recomputed_from_job() -> None:
    from app.schemas.job import JobAnalysis, JobSkill

    job = JobAnalysis.model_construct(
        skills=[JobSkill.model_construct(canonical="terraform", display="Terraform")]
    )
    f = load(target="skills", entry_id=None, display="Stale")
    assert fact_text(f, job) == "Terraform"
    assert fact_text(f, None) is None
    assert fact_text(load(target="skills", entry_id=None, canonical="nope"), job) is None
