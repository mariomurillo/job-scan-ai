"""Checker attacks on the user-confirmed location (plan 17a): fail closed."""

from loc_helpers import JOB, MODEL, gen, loc

from app.rewrite.enforce import enforce_draft
from app.rewrite.render import render_text
from app.schemas import DraftItem, ResumeDraft


def draft(location=None) -> ResumeDraft:  # type: ignore[no-untyped-def]
    d = gen(location).draft
    assert d is not None
    return d.model_copy(deep=True)


def run(d: ResumeDraft, location=None):  # type: ignore[no-untyped-def]
    return enforce_draft(d, MODEL, JOB, complete=True, user_location=location)


def codes(d: ResumeDraft) -> set[str]:
    return {v.code for v in d.violations}


def live(d: ResumeDraft, op: str) -> list[DraftItem]:
    return [i for i in d.items if i.op == op and i.decision != "rejected"]


def extra(text: str, **kw: object) -> DraftItem:
    base: dict[str, object] = {
        "id": "d900", "section": "other", "role": "contact", "text": text,
        "op": "user_contact", "origin": "user", "decision": "accepted",
    }  # fmt: skip
    base.update(kw)
    return DraftItem.model_validate(base)


def test_address_the_user_never_gave_is_reverted() -> None:
    d = draft()
    d.items.insert(2, extra("123 Main St"))
    out = run(d)
    assert not out.failed and not live(out, "user_contact")
    assert "user_contact_mismatch" in codes(out)
    assert "123 Main" not in render_text(out, MODEL, JOB)


def test_item_without_a_confirmed_location_is_reverted_even_with_other_text() -> None:
    d = draft(loc())
    out = run(d, None)  # the stored location is gone: the item must not survive
    assert not live(out, "user_contact")


def test_tampered_text_is_reverted() -> None:
    d = draft(loc())
    next(i for i in d.items if i.op == "user_contact").text = "Austin, TX 78701"
    out = run(d, loc())
    assert not live(out, "user_contact") and "user_contact_mismatch" in codes(out)


def test_tampered_attribution_is_reverted() -> None:
    for field, value in (("origin", "engine"), ("role", "bullet"), ("sources", ["s1"]),
                         ("user_fact_id", "u1")):  # fmt: skip
        d = draft(loc())
        setattr(next(i for i in d.items if i.op == "user_contact"), field, value)
        assert not live(run(d, loc()), "user_contact"), field


def test_duplicate_keeps_one() -> None:
    d = draft(loc())
    d.items.insert(3, extra("Austin, TX", id="d901"))
    out = run(d, loc())
    assert len(live(out, "user_contact")) == 1 and "user_contact_duplicate" in codes(out)


def test_other_contact_items_still_only_admit_keep() -> None:
    d = draft(loc())
    c = next(i for i in d.items if i.role == "contact" and i.op == "keep")
    c.op, c.text = "surface", "evil@example.com"
    out = run(d, loc())
    assert out.failed and "contact_modified" in codes(out)  # fails closed


def test_contact_item_without_source_and_other_op_fails() -> None:
    d = draft()
    d.items.insert(2, extra("evil@example.com", op="rephrase", origin="engine"))
    out = run(d)
    assert not live(out, "rephrase") or out.failed
    assert "evil@example.com" not in render_text(out, MODEL, JOB) if not out.failed else True


def test_engine_item_cannot_reuse_the_city_as_new_text() -> None:
    d = draft(loc())
    b = next(i for i in d.items if i.role == "bullet" and i.op == "keep")
    b.op, b.text = "condense", b.text + " Austin"
    out = run(d, loc())
    assert out.failed or "user_fact_reused" in codes(out)
