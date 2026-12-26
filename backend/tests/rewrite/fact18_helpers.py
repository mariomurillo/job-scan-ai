"""Helpers for plans 18c/18c2 tests (synthetic data only)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from ai_job_helpers import build  # noqa: E402

from app.rewrite.enforce import enforce_draft  # noqa: E402
from app.rewrite.engine import generate_draft  # noqa: E402
from app.rewrite.render import render_text  # noqa: E402
from app.rewrite.user_facts import validate_fact  # noqa: E402
from app.schemas import UserFactIn  # noqa: E402

DOC, MODEL, JOB, BASE = build()
E1, E2 = MODEL.experience[0].id, MODEL.experience[1].id
NOW = "2026-01-01T00:00:00Z"
TF = "Provisioned cloud infrastructure with Terraform for the platform team."
JPA = "Tuned the JPA/Hibernate mappings of the platform team services."


def fin(**kw: object) -> UserFactIn:
    d: dict[str, object] = {"canonical": "terraform", "target": "bullet", "entry_ids": [E1],
                            "statement": TF, "attested": True}  # fmt: skip
    d.update(kw)
    return UserFactIn.model_validate(d)


def mk(*existing, **kw):  # type: ignore[no-untyped-def]
    return validate_fact(fin(**kw), BASE, MODEL, JOB, list(existing), NOW)


def gen(facts, job=JOB, **kw):  # type: ignore[no-untyped-def]
    res = generate_draft(DOC, MODEL, job, user_facts=facts, **kw)
    assert res.ok and res.draft is not None
    return res


def codes(draft, facts, job=JOB, model=MODEL) -> set[str]:  # type: ignore[no-untyped-def]
    out = enforce_draft(draft, model, job, complete=True, user_facts=facts)
    return {v.code for v in out.violations}


def text_of(draft, facts, job=JOB, model=MODEL) -> str:  # type: ignore[no-untyped-def]
    return render_text(draft, model, job, user_facts=facts)
