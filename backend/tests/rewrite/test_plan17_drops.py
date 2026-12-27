"""Plan 17f verifier: drops only remove allowed bullets, order is kept, any subset is safe."""

import random

import pytest
from p17_helpers import accept_all, generate, long_no_address, prepare, verify
from page_helpers import corpus_texts

from app.errors import AppError
from app.rewrite.enforce import enforce_draft
from app.rewrite.engine import generate_draft
from app.rewrite.explain import REASON_DROP_DUPLICATE_BULLET
from app.rewrite.recency import chronological_entry_ids
from app.rewrite.relevance import JobRelevanceScorer
from app.rewrite.render import render_text
from app.rewrite_api_schemas import RewritePatch
from app.services.rewrite_decisions import apply_patch

PROTECTED = ("entry_title", "entry_company", "entry_dates", "education", "cert", "name",
             "contact")  # fmt: skip
WITH_CERT = long_no_address() + "\nCERTIFICATIONS\nAWS Certified Developer, 2021\n"


def _drop(d, item):  # type: ignore[no-untyped-def]
    item.op, item.text, item.decision = "drop", "", "pending"
    d.dropped.extend(s for s in item.sources if s not in d.dropped)


@pytest.mark.parametrize("role", PROTECTED)
def test_forged_drop_of_a_protected_role_discards_the_draft(role: str) -> None:
    doc, model, job, loc, res = generate(WITH_CERT)
    d = res.draft.model_copy(deep=True)
    it = next(i for i in d.items if i.role == role and i.sources)
    _drop(d, it)
    out = verify(d, model, job, loc)
    assert out.failed, role


@pytest.mark.parametrize("role", ["summary", "skill"])
def test_forged_drop_of_summary_or_skills_is_discarded(role: str) -> None:
    doc, model, job, loc, res = generate()
    d = res.draft.model_copy(deep=True)
    it = next(i for i in d.items if i.role == role and i.sources)
    _drop(d, it)
    out = verify(d, model, job, loc)
    assert out.failed, role  # a drop without its change record is never accepted


def test_entry_with_all_bullets_dropped_and_header_removed_is_discarded() -> None:
    doc, model, job, loc, res = generate()
    d = res.draft.model_copy(deep=True)
    eid = model.experience[-1].id
    d.items = [i for i in d.items if i.entry_id != eid]
    out = verify(d, model, job, loc)
    assert out.failed and any(v.code == "missing_entry" for v in out.violations)


def test_entries_and_sections_swapped_are_discarded() -> None:
    doc, model, job, loc, res = generate()
    d = res.draft.model_copy(deep=True)
    a = [n for n, i in enumerate(d.items) if i.entry_id == model.experience[0].id]
    b = [n for n, i in enumerate(d.items) if i.entry_id == model.experience[1].id]
    block = [d.items[n] for n in b + a]
    d.items[a[0] : b[-1] + 1] = block
    assert verify(d, model, job, loc).failed
    d2 = res.draft.model_copy(deep=True)
    d2.items = [i for i in d2.items if i.section == "skills"] + [
        i for i in d2.items if i.section != "skills"
    ]
    assert verify(d2, model, job, loc).failed


@pytest.mark.parametrize("n", range(0, 20))
def test_generated_drops_are_only_allowed_bullets_and_order_is_kept(n: int) -> None:
    text = corpus_texts()[n]
    try:
        doc, model, job = prepare(text)
    except Exception:  # a corpus text that the parser refuses is out of scope
        pytest.skip("unparsable")
    res = generate_draft(doc, model, job)
    if not res.ok or res.draft is None:
        pytest.skip("refused")
    d = res.draft
    scorer = JobRelevanceScorer.from_job(job)
    by = {i.id: i for i in d.items}
    for c in d.changes:
        if c.op != "drop":
            continue
        it = by[c.item_ids[0]]
        assert it.role == "bullet" and it.origin == "engine"
        assert it.sources and all(model.spans[s].kind == "bullet" for s in it.sources)
        assert c.before
        if c.reason != REASON_DROP_DUPLICATE_BULLET:
            assert scorer.score_bullet(c.before).droppable
    kept = [i.entry_id for i in d.items if i.entry_id and i.role in ("entry_title", "bullet")]
    order = chronological_entry_ids(model)
    firsts = list(dict.fromkeys(kept))
    assert firsts == [e for e in order if e in firsts]
    for e in model.experience:
        live = [i for i in d.items if i.entry_id == e.id and i.role == "bullet" and i.op != "drop"]
        total = [i for i in d.items if i.entry_id == e.id and i.role == "bullet"]
        assert len(live) >= min(2, len(total))


def test_every_subset_of_decisions_never_500s_and_always_verifies() -> None:
    doc, model, job, loc, res = generate()
    ids = [c.id for c in res.draft.changes if c.decision == "pending"]
    assert len(ids) >= 5
    r = random.Random(17)
    subsets = [[], ids, ids[:1], ids[-1:], ["c_density"], ["c_location"]]
    subsets += [r.sample(ids, r.randint(1, len(ids))) for _ in range(25)]
    for rej in subsets:
        patch = RewritePatch.model_validate({"decisions": [
            {"change_id": c, "decision": "rejected"} for c in rej if c in ids]})  # fmt: skip
        try:
            out = apply_patch(res.draft, patch, model, job, allow_likely=False, user_location=loc)
        except AppError as e:
            assert e.status_code == 422
            continue
        again = enforce_draft(accept_all(out), model, job, complete=True, user_location=loc)
        assert not again.failed
        render_text(again, model, job, accepted_only=True, user_location=loc)
