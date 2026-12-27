"""Resume order is a commitment: sections and entries are never reordered (plan 16g)."""

import pytest
from noinv_helpers import OK_CASES, load, txt_of

from app.parsing import parse_resume
from app.rewrite import build_resume_model
from app.rewrite.check_structure import CANONICAL_SECTION_ORDER
from app.rewrite.enforce import enforce_draft
from app.rewrite.recency import chronological_entry_ids

PARAMS = pytest.mark.parametrize("case", OK_CASES, ids=[c.id for c in OK_CASES])


def _blocks(draft, model, role_of):  # type: ignore[no-untyped-def]
    """Item index ranges: one per experience entry or per section, in draft order."""
    out: dict = {}  # type: ignore[type-arg]
    for n, it in enumerate(draft.items):
        k = role_of(it)
        if k is not None:
            out.setdefault(k, []).append(n)
    return out


def _move(draft, idx_a: list[int], before: int):  # type: ignore[no-untyped-def]
    items = list(draft.items)
    block = [items[k] for k in idx_a]
    rest = [i for k, i in enumerate(items) if k not in idx_a]
    pos = before - len([k for k in idx_a if k < before])
    return draft.model_copy(update={"items": rest[:pos] + block + rest[pos:]})


@PARAMS
def test_output_keeps_entry_and_section_order(case) -> None:  # type: ignore[no-untyped-def]
    doc, model, job, draft = load(case)
    out_doc = parse_resume(None, None, txt_of(draft, model))
    out_model = build_resume_model(out_doc)
    by_id = {e.id: e for e in model.experience}
    src = [
        " ".join(model.spans[by_id[eid].company].text.split())
        for eid in chronological_entry_ids(model)
        if by_id[eid].company
    ]
    got = [
        " ".join(out_model.spans[e.company].text.split()) for e in out_model.experience if e.company
    ]
    assert got == src
    src_kinds = {x.kind for x in doc.sections}
    out_kinds = [x.kind for x in out_doc.sections]
    assert list(dict.fromkeys(out_kinds)) == [
        k for k in CANONICAL_SECTION_ORDER if k in set(out_kinds)
    ]
    assert set(out_kinds) - src_kinds <= {"summary"}  # the only section added is summary


@PARAMS
def test_bullets_never_leave_their_entry(case) -> None:  # type: ignore[no-untyped-def]
    doc, model, job, draft = load(case)
    for it in draft.items:
        if it.role == "bullet" and it.sources:
            assert model.spans[it.sources[0]].entry_id == it.entry_id


@PARAMS
def test_tampered_entry_swap_is_discarded(case) -> None:  # type: ignore[no-untyped-def]
    doc, model, job, draft = load(case)
    by_entry = _blocks(
        draft,
        model,
        lambda i: (
            i.entry_id
            if i.role
            in (
                "entry_title",
                "entry_company",
                "entry_dates",
                "entry_location",
                "entry_tech_stack",
                "bullet",
            )
            else None
        ),
    )
    first, second = [by_entry[eid] for eid in chronological_entry_ids(model)[:2]]
    bad = _move(draft, first, second[-1] + 1)
    out = enforce_draft(bad, model, job, complete=True)
    assert (
        out.failed and out.items == [] and "reordered_entries" in {v.code for v in out.violations}
    )


@PARAMS
def test_tampered_section_swap_is_discarded(case) -> None:  # type: ignore[no-untyped-def]
    doc, model, job, draft = load(case)
    by_sec = _blocks(draft, model, lambda i: i.section)
    bad = _move(draft, by_sec["experience"], len(draft.items))  # experience last
    out = enforce_draft(bad, model, job, complete=True)
    assert out.failed and "reordered_sections" in {v.code for v in out.violations}


def test_tampered_bullet_move_across_entries_is_discarded() -> None:
    doc, model, job, draft = load(OK_CASES[0])
    b = next(i for i in draft.items if i.role == "bullet")
    other = next(e.id for e in model.experience if e.id != b.entry_id)
    items = [i.model_copy(update={"entry_id": other}) if i.id == b.id else i for i in draft.items]
    out = enforce_draft(draft.model_copy(update={"items": items}), model, job, complete=True)
    assert out.failed
