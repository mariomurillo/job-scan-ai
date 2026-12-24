"""Plan 17b adversarial: a tampered draft can never drop what the plan protects."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from length_helpers import gen, long_resume  # noqa: E402

from app.rewrite.config import WORDS_MAX  # noqa: E402
from app.rewrite.enforce import enforce_draft  # noqa: E402
from app.rewrite.fit_pages import _score  # noqa: E402
from app.rewrite.length import plan_drops, words_of  # noqa: E402
from app.rewrite.relevance import job_weights  # noqa: E402


def _drop(d, it):  # type: ignore[no-untyped-def]
    it.op, it.text = "drop", ""
    d.dropped.append(it.sources[0])


def test_forged_drop_of_protected_roles_fails_verification() -> None:
    _, model, job, r = gen(long_resume(3, 5))
    for role in ("entry_title", "entry_company", "entry_dates", "education", "name"):
        d = r.draft.model_copy(deep=True)
        it = next(i for i in d.items if i.role == role)
        _drop(d, it)
        assert enforce_draft(d, model, job, complete=True).failed, role


def test_forged_entry_removal_and_reorder_fail() -> None:
    _, model, job, r = gen(long_resume(3, 5))
    d = r.draft.model_copy(deep=True)
    eid = model.experience[1].id
    d.items = [i for i in d.items if i.entry_id != eid]
    assert enforce_draft(d, model, job, complete=True).failed
    d2 = r.draft.model_copy(deep=True)
    a = [n for n, i in enumerate(d2.items) if i.entry_id == model.experience[0].id]
    b = [n for n, i in enumerate(d2.items) if i.entry_id == model.experience[1].id]
    d2.items[a[0]], d2.items[b[0]] = d2.items[b[0]], d2.items[a[0]]
    assert enforce_draft(d2, model, job, complete=True).failed


def test_user_facts_and_llm_bullets_are_never_candidates() -> None:
    _, model, job, r = gen(long_resume(6, 10))
    d = r.draft.model_copy(deep=True)
    for i in d.items:
        if i.role == "bullet" and i.op == "keep":
            i.origin = "llm"
    before = words_of(d)
    ids = plan_drops(d, model, job_weights(job), lambda x: words_of(x) <= 0)
    assert ids == [] and words_of(d) == before


def test_implication_anchor_spans_are_protected() -> None:
    _, model, job, r = gen(long_resume(6, 10))
    d = r.draft.model_copy(deep=True)
    victims = [i for i in d.items if i.role == "bullet" and i.op == "keep"]
    d.implied = []
    from app.schemas import Evidence, ImpliedSkill

    spans = [s for v in victims for s in v.sources]
    ev = Evidence(kind="implied", spans=spans)
    d.implied = [ImpliedSkill(canonical="x", display="x", importance=1, evidence=ev)]
    assert plan_drops(d, model, job_weights(job), lambda x: words_of(x) <= 0) == []


def test_guard_score_never_lower_with_drops() -> None:
    doc, model, job, r = gen(long_resume(6, 10))
    with_drops = _score(r.draft, model, job, set())
    d = r.draft.model_copy(deep=True)
    for c in list(d.changes):
        if c.id.startswith("c_drop_"):
            it = next(i for i in d.items if i.id == c.item_ids[0])
            it.op, it.text = "keep", c.before
    assert with_drops >= _score(d, model, job, set())
    assert WORDS_MAX
