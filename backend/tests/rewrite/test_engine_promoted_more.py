"""Plan 19c: checker, user facts and LLM redaction with a promoted entry (synthetic data)."""
# ruff: noqa: E501

from engine_helpers import JD_JAVA, run
from llm_helpers import FakeCompleter, data_of, edits, go
from test_engine_promoted import cv

from app.nlp import analyze_job, normalize_text
from app.rewrite.checker import verify_draft
from app.rewrite.engine import generate_draft
from app.rewrite.redact import _recent_ids, redact_for_llm
from app.rewrite.user_facts import validate_fact
from app.schemas import UserFactIn

SMALL = cv(per=4)
NOW = "2026-01-01T00:00:00Z"


def base():  # type: ignore[no-untyped-def]
    doc, model, job, res = run(SMALL, JD_JAVA)
    assert res.ok and res.draft is not None
    assert [e.id for e in model.experience] == ["e1", "e2", "e3", "p1"]
    return doc, model, job, res


def codes(d, model, job) -> set[str]:  # type: ignore[no-untyped-def]
    return {v.code for v in verify_draft(d, model, job)}


def test_baseline_has_no_violations() -> None:
    _, model, job, res = base()
    assert codes(res.draft, model, job) == set()


def test_moving_p1_before_e1_is_reordered_entries() -> None:
    _, model, job, res = base()
    d = res.draft
    e1 = [i for i in d.items if i.entry_id == "e1"]
    p1 = [i for i in d.items if i.entry_id == "p1"]
    first_idx = min(d.items.index(p1[0]), d.items.index(e1[0]))
    before = [i for i in d.items[:first_idx] if i not in e1 and i not in p1]
    after = [i for i in d.items[first_idx:] if i not in e1 and i not in p1]
    d.items = [
        *before,
        *e1,
        *p1,
        *after,
    ]  # reverse-chronological order requires p1 (2022) before e1 (2018)
    assert "reordered_entries" in codes(d, model, job)


def test_bullet_moved_out_of_p1_is_flagged() -> None:
    _, model, job, res = base()
    d = res.draft
    b = next(i for i in d.items if i.entry_id == "p1" and i.role == "bullet")
    b.entry_id = "e1"
    assert codes(d, model, job) & {"moved_bullet", "reordered_entries", "merged_entries"}


def test_promoted_header_spans_cannot_be_dropped() -> None:
    _, model, job, res = base()
    d = res.draft
    t = next(i for i in d.items if i.entry_id == "p1" and i.role == "entry_title")
    t.op, t.text = "drop", ""
    assert codes(d, model, job)


def test_missing_item_for_promoted_span_is_unaccounted() -> None:
    _, model, job, res = base()
    d = res.draft
    d.items = [i for i in d.items if not (i.entry_id == "p1" and i.role == "entry_dates")]
    assert "unaccounted_span" in {v.code for v in verify_draft(d, model, job, complete=True)}


def test_user_fact_on_p1_lands_inside_p1() -> None:
    doc, model, job, res = base()
    stmt = "Provisioned cloud infrastructure with Terraform for the platform team."
    fin = UserFactIn.model_validate(
        {
            "canonical": "terraform",
            "target": "bullet",
            "entry_ids": ["p1"],
            "statement": stmt,
            "attested": True,
        }
    )
    f = validate_fact(fin, res.draft, model, job, [], NOW)
    out = generate_draft(doc, model, job, user_facts=[f])
    assert out.ok and out.draft is not None
    its = out.draft.items
    ub = next(i for i in its if i.user_fact_id == f.id)
    assert ub.entry_id == "p1" and [i for i in its if i.entry_id == "p1"][-1].id == ub.id
    assert not verify_draft(out.draft, model, job, user_facts=[f])


def test_llm_redacts_p1_company_and_counts_it_recent() -> None:
    doc, model, job, res = base()
    comp = FakeCompleter(lambda p: edits())
    go(doc, model, job, res, comp)
    assert comp.prompts
    body = comp.prompts[0].split("\n\nDATA:\n", 1)[1]
    assert "Globex" not in body
    pay = redact_for_llm(model, res.draft, doc)
    assert "Globex Inc" in pay.companies.values()
    assert data_of(comp.prompts[0])


def test_recent_ids_use_recency_with_many_entries() -> None:
    doc, model, job, res = run(cv(per=3), JD_JAVA)
    assert [e.id for e in model.experience][-1] == "p1"
    assert "p1" in _recent_ids(model)
    pay = redact_for_llm(model, res.draft, doc)
    assert any(i.id for i in pay.items)
    assert analyze_job(normalize_text(JD_JAVA), None, None)
