"""Plan 17f verifier: attacks on the 'nothing invented' and 'order preserved' commitments."""

import pytest
from p17_helpers import accept_all, generate, long_no_address, verify

from app.rewrite.export.density import density_of
from app.rewrite.render import render_text
from app.schemas import DraftItem


def _forged(text: str, **kw: object) -> DraftItem:
    base: dict[str, object] = {
        "id": "d9000", "section": "other", "role": "contact", "text": text,
        "op": "user_contact", "origin": "user", "decision": "accepted",
    }  # fmt: skip
    base.update(kw)
    return DraftItem.model_validate(base)


def _codes(d) -> set[str]:  # type: ignore[no-untyped-def]
    return {v.code for v in d.violations}


def _live(d, op):  # type: ignore[no-untyped-def]
    return [i for i in d.items if i.op == op and i.decision != "rejected"]


@pytest.mark.parametrize(
    "text",
    [
        "Boston, MA",
        "12 Elm Street, Austin, TX",
        "Austin, TX 78701",
        "Austin, TX | +1 555 010 2222",
        "Austin, TX\nCall me",
    ],
)
def test_contact_with_unconfirmed_or_extended_text_is_reverted(text: str) -> None:
    doc, model, job, loc, res = generate(location=False)
    d = res.draft.model_copy(deep=True)
    d.items.insert(2, _forged(text))
    out = verify(d, model, job, None)
    assert not out.failed and not _live(out, "user_contact")
    assert text.split(",")[0] not in render_text(out, model, job, accepted_only=False)


def test_extended_text_with_a_real_confirmed_location_is_reverted() -> None:
    doc, model, job, loc, res = generate()
    d = res.draft.model_copy(deep=True)
    next(i for i in d.items if i.op == "user_contact").text = "Austin, TX 78701"
    out = verify(d, model, job, loc)
    assert not _live(out, "user_contact") and "user_contact_mismatch" in _codes(out)


def test_second_location_item_is_reverted_and_first_survives() -> None:
    doc, model, job, loc, res = generate()
    d = res.draft.model_copy(deep=True)
    d.items.insert(3, _forged("Austin, TX", id="d9001"))
    out = verify(d, model, job, loc)
    assert len(_live(out, "user_contact")) == 1 and "user_contact_duplicate" in _codes(out)


@pytest.mark.parametrize("op,sources", [("keep", []), ("keep", ["no_such_span"])])
def test_contact_keep_without_valid_source_is_reverted(op: str, sources: list[str]) -> None:
    doc, model, job, loc, res = generate(location=False)
    d = res.draft.model_copy(deep=True)
    d.items.insert(2, _forged("Austin, TX", op=op, sources=sources, origin="engine"))
    out = verify(d, model, job, None)
    assert not any(i.text == "Austin, TX" and i.decision != "rejected" for i in out.items)


def test_contact_keep_with_source_of_another_kind_is_reverted() -> None:
    doc, model, job, loc, res = generate(location=False)
    sid = next(s.id for s in model.spans.values() if s.kind == "bullet")
    d = res.draft.model_copy(deep=True)
    d.items.insert(2, _forged("Austin, TX", op="keep", sources=[sid], origin="engine"))
    out = verify(d, model, job, None)
    assert not any(i.text == "Austin, TX" and i.decision != "rejected" for i in out.items)


def test_llm_rephrase_that_adds_the_city_is_reverted() -> None:
    doc, model, job, loc, res = generate()
    d = res.draft.model_copy(deep=True)
    b = next(i for i in d.items if i.role == "bullet" and i.op == "keep" and i.sources)
    b.op, b.origin, b.text = "rephrase", "llm", b.text + " in Austin, TX"
    out = verify(d, model, job, loc)
    assert "Austin" not in " ".join(
        i.text for i in out.items if i.decision != "rejected" and i.op != "user_contact"
    )


def test_new_contact_ops_for_email_phone_link_are_never_accepted() -> None:
    doc, model, job, loc, res = generate(location=False)
    for text in ("new.person@example.org", "+1 555 010 3333", "https://example.org/in/x"):
        d = res.draft.model_copy(deep=True)
        d.items.insert(2, _forged(text))
        out = verify(d, model, job, None)
        assert text not in render_text(out, model, job, accepted_only=False)


def test_forged_c_location_change_without_item_does_not_leak() -> None:
    doc, model, job, loc, res = generate(location=False)
    d = res.draft.model_copy(deep=True)
    from app.schemas import Change

    d.changes.append(Change(id="c_location", op="user_contact", item_ids=[],
                            after="Nowhere, ZZ", reason="x", decision="accepted"))  # fmt: skip
    out = verify(d, model, job, None)
    assert "Nowhere" not in render_text(out, model, job, accepted_only=False)


@pytest.mark.parametrize("after", ["6 pt", "Compact spacing (6 pt, 5 mm margins)", None, ""])
def test_forged_density_never_compacts(after: str | None) -> None:
    doc, model, job, loc, res = generate(long_no_address(10, 9))
    d = accept_all(res.draft)
    ch = next(c for c in d.changes if c.id == "c_density")
    ch.after = after
    out = verify(d, model, job, loc)
    assert density_of(out) == "normal"
    assert not out.failed


def test_forged_density_id_on_other_changes_and_item_ids() -> None:
    doc, model, job, loc, res = generate(long_no_address(10, 9))
    d = accept_all(res.draft)
    ch = next(c for c in d.changes if c.id == "c_density")
    ch.item_ids = [d.items[0].id]
    out = verify(d, model, job, loc)
    assert density_of(out) == "normal"
