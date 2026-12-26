"""Helpers for the user-fact tests (synthetic data only)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from draft_helpers import RESUME  # noqa: E402
from engine_helpers import JD_JAVA, run  # noqa: E402

from app.rewrite.engine import generate_draft  # noqa: E402
from app.schemas import UserFactIn  # noqa: E402

NOW = "2026-01-01T00:00:00Z"
STMT = "Provisioned cloud infrastructure with Terraform for the platform team."
DOC, MODEL, JOB, BASE = run(RESUME, JD_JAVA)
EID = MODEL.experience[0].id


def fin(**kw: object) -> UserFactIn:
    d: dict[str, object] = {"canonical": "terraform", "target": "bullet", "entry_ids": [EID],
                            "statement": STMT, "attested": True}  # fmt: skip
    d.update(kw)
    return UserFactIn.model_validate(d)


def gen(facts: list):  # type: ignore[no-untyped-def,type-arg]
    return generate_draft(DOC, MODEL, JOB, user_facts=facts)
