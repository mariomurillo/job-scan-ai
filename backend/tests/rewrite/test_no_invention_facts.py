"""With user facts, the only text beyond the resume is the confirmed fact itself (16g)."""

import pytest
from noinv_helpers import OK_CASES, invented, load, txt_of

from app.nlp.taxonomy import load_taxonomy
from app.parsing import parse_resume
from app.rewrite import build_resume_model
from app.rewrite.engine import generate_draft
from app.rewrite.recency import chronological_entry_ids
from app.rewrite.user_facts import validate_fact
from app.rewrite_api_schemas import RewritePatch
from app.schemas import UserFactIn
from app.services import rewrite_decisions as dec

STMT = "Provisioned cloud infrastructure with Terraform for the platform team."
CASES = [c for c in OK_CASES if c.id in ("senior_spring_text", "data_postgres_text", "senior_docx")]


@pytest.mark.parametrize("case", CASES, ids=[c.id for c in CASES])
def test_only_the_confirmed_fact_exceeds_the_source(case) -> None:  # type: ignore[no-untyped-def]
    doc, model, job, base = load(case)
    gaps = {g.canonical for g in base.gaps}
    other = sorted(gaps - {"terraform"} - {"job_title"})[0]
    assert "terraform" in gaps
    disp = load_taxonomy().skills[other].display
    entry = chronological_entry_ids(model)[0]
    ins = [
        UserFactIn(canonical="terraform", target="bullet", entry_ids=[entry],
                   statement=STMT, attested=True),
        UserFactIn(canonical=other, target="skills", entry_ids=[entry], attested=True),
    ]  # fmt: skip
    facts: list = []  # type: ignore[type-arg]
    for i in ins:
        facts.append(validate_fact(i, base, model, job, facts, "2026-01-01T00:00:00Z"))
    res = generate_draft(doc, model, job, user_facts=facts)
    assert res.ok and res.draft is not None
    draft = dec.apply_patch(
        res.draft, RewritePatch(accept_all=True), model, job, allow_likely=False, user_facts=facts
    )
    out = txt_of(draft, model)
    assert STMT in out and disp in out
    assert not {k: v for k, v in invented(out, doc.text, STMT + " " + disp).items() if v}
    # without the extra allowance the surplus is exactly the fact (nothing else leaked in)
    surplus = invented(out, doc.text)
    assert surplus["numbers"] == set() and surplus["months"] == set()
    assert surplus["skills"] <= {"terraform", other}
    # the fact stays attached to its entry
    out_model = build_resume_model(parse_resume(None, None, out))
    first = out_model.experience[0].id
    mine = [sp.text.strip() for sp in out_model.spans.values() if sp.entry_id == first]
    assert any(STMT in t for t in mine)
