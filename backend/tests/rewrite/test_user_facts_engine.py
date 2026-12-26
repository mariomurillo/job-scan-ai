"""User facts inside the draft: identity, placement, implications, checker (plan 16c2)."""
# ruff: noqa: E501

from draft_helpers import RESUME
from engine_helpers import JD_JAVA, run
from uf_helpers import BASE, JOB, MODEL, NOW, STMT, fin, gen

from app.rewrite.enforce import enforce_draft
from app.rewrite.engine import generate_draft
from app.rewrite.user_facts import validate_fact


def mk(*existing, **kw):  # type: ignore[no-untyped-def]
    return validate_fact(fin(**kw), BASE.draft, MODEL, JOB, list(existing), NOW)


def test_zero_facts_is_byte_identical() -> None:
    assert gen([]).model_dump_json() == BASE.model_dump_json()


def test_bullet_is_last_of_its_entry_and_skill_last_of_skills() -> None:
    b = mk()
    s = mk(b, target="skills", statement=None, canonical="aws")
    res = gen([b, s])
    assert res.ok and res.draft is not None
    its = res.draft.items
    ub = next(i for i in its if i.user_fact_id == b.id)
    assert ub.origin == "user" and ub.op == "user_fact" and ub.decision == "accepted"
    last_of_entry = [i for i in its if i.entry_id == b.entry_ids[0]][-1]
    assert last_of_entry.id == ub.id and ub.text == STMT
    us = next(i for i in its if i.user_fact_id == s.id)
    assert [i for i in its if i.role == "skill"][-1].id == us.id and us.text == "AWS"
    assert all(i.origin == "user" for i in its if i.op == "user_fact")
    assert not any(i.origin == "user" for i in its if i.op != "user_fact")
    assert {g.canonical for g in res.draft.gaps}.isdisjoint({"terraform", "aws"})


def test_fact_does_not_anchor_implications_and_java_stays_a_gap() -> None:
    text = RESUME.replace("Spring Boot and PostgreSQL", "PostgreSQL").replace(", Spring Boot", "")
    doc, model, job, base = run(text, JD_JAVA)
    assert base.draft is not None and "spring boot" in {g.canonical for g in base.draft.gaps}
    f = validate_fact(fin(canonical="spring boot", target="skills", entry_ids=[model.experience[0].id],
                          statement=None), base.draft, model, job, [], NOW)  # fmt: skip
    res = generate_draft(doc, model, job, user_facts=[f])
    assert res.ok and res.draft is not None
    assert "java" in {g.canonical for g in res.draft.gaps}
    assert not any(i.op == "imply" for i in res.draft.items)
    assert all(i.implication is None or i.implication.anchor != "spring boot"
               for i in res.draft.items)  # fmt: skip


def test_estimate_fields() -> None:
    res = gen([mk(target="skills", statement=None, canonical="aws")])
    assert res.scores is not None and res.scores.after_resume_only <= res.scores.after_accepted
    assert gen([]).scores.after_resume_only == gen([]).scores.after_accepted  # type: ignore[union-attr]


def test_checker_attributes_and_fails_closed() -> None:
    f = mk()
    res = gen([f])
    assert res.draft is not None
    d = res.draft.model_copy(deep=True)
    ui = next(i for i in d.items if i.op == "user_fact")
    ok = enforce_draft(d, MODEL, JOB, complete=True, user_facts=[f])
    assert not ok.failed and not ok.violations
    codes = lambda x, **k: {v.code for v in enforce_draft(x, MODEL, JOB, **k).violations}  # noqa: E731
    assert "user_fact_unsupported" in codes(d, complete=True)  # no facts supplied
    ui.text += " and also managed AWS accounts"  # edited text: not the confirmed fact
    assert "user_fact_mismatch" in codes(d, complete=True, user_facts=[f])
    d2 = res.draft.model_copy(deep=True)
    d2.items[0].origin = "user"
    assert "user_fact_reused" in codes(d2, user_facts=[f])
    d3 = res.draft.model_copy(deep=True)
    d3.items[3].text = d3.items[3].text + " Led Kafka migration."  # non-source text
    assert any(v for v in enforce_draft(d3, MODEL, JOB, user_facts=[f]).violations)
