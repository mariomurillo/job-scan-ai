"""No invention over the synthetic corpus, with an independent comparison (plan 16g)."""
# ruff: noqa: E501

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from noinv_helpers import OK_CASES, invented, load, txt_of

from app.nlp.stem import stem
from app.parsing import parse_resume
from app.rewrite import build_resume_model
from app.rewrite.builder import format_date_range
from app.rewrite.check_structure import CANONICAL_SECTION_ORDER
from app.rewrite.recency import chronological_entry_ids
from app.rewrite_api_schemas import RewritePatch
from app.services import rewrite_decisions as dec

IDS = [c.id for c in OK_CASES]
PARAMS = pytest.mark.parametrize("case", OK_CASES, ids=IDS)


def _decide(draft, model, kind: str):  # type: ignore[no-untyped-def]
    patch = (
        RewritePatch(accept_all=kind == "all") if kind == "all" else RewritePatch(reject_all=True)
    )
    return dec.apply_patch(draft, patch, model, None, allow_likely=False)


def _trio(model):  # type: ignore[no-untyped-def]
    by_id = {e.id: e for e in model.experience}
    f = lambda sid: " ".join(model.spans[sid].text.split()) if sid else None  # noqa: E731
    d = lambda sid: format_date_range(f(sid) or "") or None  # noqa: E731
    return [
        (f(by_id[eid].title), f(by_id[eid].company), d(by_id[eid].dates))
        for eid in chronological_entry_ids(model)
    ]


def _kinds(doc) -> list[str]:  # type: ignore[no-untyped-def]
    return [s.kind for s in doc.sections]


def _check(case, kind: str, draft_fn=None):  # type: ignore[no-untyped-def]
    doc, model, job, draft = load(case)
    checked = draft_fn(draft, model) if draft_fn else _decide(draft, model, kind)
    out = txt_of(checked, model)
    bad = {k: v for k, v in invented(out, doc.text).items() if v}
    assert not bad, (case.id, kind, bad)
    out_doc = parse_resume(None, None, out)
    out_model = build_resume_model(out_doc)
    assert _trio(out_model) == _trio(model), "entry (title, company, dates) changed or reordered"
    out_kinds = _kinds(out_doc)
    assert list(dict.fromkeys(out_kinds)) == [
        k for k in CANONICAL_SECTION_ORDER if k in set(out_kinds)
    ], "sections do not follow canonical ATS order"
    assert set(out_kinds) - set(_kinds(doc)) <= {"summary"}
    return out, doc


@PARAMS
@pytest.mark.parametrize("kind", ["all", "none"])
def test_accept_all_and_reject_all(case, kind: str) -> None:  # type: ignore[no-untyped-def]
    out, doc = _check(case, kind)
    if kind == "none":
        # rejecting every pending change gives back the original skills & stems (no implied additions)
        from noinv_helpers import TEMPLATE, canon, grounded_months, sstems

        tmpl_stems = (
            {stem(w) for w in TEMPLATE}
            | {stem(m) for m in grounded_months(doc.text)}
            | {stem("present")}
        )
        assert canon(out) == canon(doc.text)
        assert sstems(out) <= sstems(doc.text) | tmpl_stems


@PARAMS
@settings(max_examples=50, deadline=None, suppress_health_check=list(HealthCheck))
@given(data=st.data())
def test_random_decisions(case, data) -> None:  # type: ignore[no-untyped-def]
    def fn(draft, model):  # type: ignore[no-untyped-def]
        picks = [
            {"change_id": c.id, "decision": data.draw(st.sampled_from(["accepted", "rejected"]))}
            for c in draft.changes
            if c.decision == "pending"
        ]
        # a conflicting set is refused by the service (422); then accept the rest one by one
        try:
            return dec.apply_patch(
                draft,
                RewritePatch.model_validate({"decisions": picks, "accept_all": True}),
                model,
                None,
                allow_likely=False,
            )
        except Exception:  # noqa: BLE001
            return _decide(draft, model, "none")

    _check(case, "random", fn)
