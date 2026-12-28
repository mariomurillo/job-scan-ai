"""Plan 18c: properties of user facts in the draft (synthetic data only)."""

import dataclasses
import json

from engine_helpers import JD_JAVA, run
from fact18_helpers import DOC, E1, E2, JOB, JPA, MODEL, TF, gen, mk, text_of
from length_helpers import long_resume

from app.rewrite.engine import generate_draft
from app.rewrite.redact import redact_for_llm
from app.rewrite.types import RewriteOptions
from app.rewrite.user_facts import validate_fact
from app.schemas import UserFactIn

NOW = "2026-01-01T00:00:00Z"


def _many():  # type: ignore[no-untyped-def]
    a = mk(canonical="jpa/hibernate", statement=JPA)
    b = mk(a, canonical="terraform", target="skills", statement=None, entry_ids=[E1, E2])
    c = mk(a, b, canonical="query optimization", target="skills", statement=None)
    d = mk(a, b, c, canonical="aws", statement="Ran AWS deployments for the platform team.",
           entry_ids=[E2])  # fmt: skip
    return [a, b, c, d]


def test_each_fact_once_and_exact_display() -> None:
    facts = _many()
    res = gen(facts)
    ids = [i.user_fact_id for i in res.draft.items if i.op == "user_fact"]
    assert sorted(ids) == sorted(f.id for f in facts)
    out = text_of(res.draft, facts)
    for s in ("Terraform", "query optimization", JPA, "Ran AWS deployments"):
        assert out.count(s) >= 1
    assert out.count("Terraform") == 1 and out.count("query optimization") == 1


def test_fact_text_only_in_user_items() -> None:
    facts = _many()
    res = gen(facts)
    stm = {f.statement for f in facts if f.statement}
    for i in res.draft.items:
        if i.origin != "user":
            assert i.text not in stm and i.user_fact_id is None


def test_facts_do_not_add_implied_and_only_remove_their_own() -> None:
    base = gen([]).draft
    facts = _many()
    got = gen(facts).draft
    mine = {f.canonical for f in facts}
    assert {i.canonical for i in got.implied} <= {i.canonical for i in base.implied}
    assert {i.canonical for i in base.implied} - {i.canonical for i in got.implied} <= mine


def test_removing_all_facts_equals_no_facts() -> None:
    assert gen([]).model_dump() == generate_draft(DOC, MODEL, JOB, user_facts=[]).model_dump()


def test_redact_payload_never_has_facts() -> None:
    facts = _many()
    res = gen(facts)
    blob_off = json.dumps(
        dataclasses.asdict(redact_for_llm(MODEL, res.draft, DOC, polish_user_facts=False))
    )
    assert TF not in blob_off and JPA not in blob_off and "Ran AWS" not in blob_off
    assert "query optimization" not in blob_off and "Hibernate" not in blob_off

    pay_on = redact_for_llm(MODEL, res.draft, DOC, polish_user_facts=True)
    items_blob = json.dumps([dataclasses.asdict(i) for i in pay_on.items])
    assert "query optimization" not in items_blob and "Terraform" not in items_blob
    assert "Orbit Systems" not in items_blob and "Lumen Works" not in items_blob
    assert JPA in items_blob and "Ran AWS deployments" in items_blob


def test_length_drops_never_target_user_items() -> None:
    text = long_resume(6, 10)
    doc, model, job, base = run(text, JD_JAVA, RewriteOptions())
    inp = UserFactIn(canonical="terraform", target="bullet", entry_ids=[model.experience[0].id],
                     statement=TF, attested=True)  # fmt: skip
    f = validate_fact(inp, base.draft, model, job, [], NOW)
    res = generate_draft(doc, model, job, RewriteOptions(fit_length=True), user_facts=[f])
    assert res.ok and res.draft is not None
    user_ids = {i.id for i in res.draft.items if i.op == "user_fact"}
    assert user_ids
    dropped = {iid for c in res.draft.changes if c.op == "drop" for iid in c.item_ids}
    assert dropped and not dropped & user_ids
