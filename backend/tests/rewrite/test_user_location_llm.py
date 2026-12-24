"""The confirmed location is never sent to an LLM (plan 17a2)."""

from llm_helpers import FakeCompleter, edits
from loc_helpers import NO_ADDR, NOW, lin

from app.rewrite.engine import generate_draft
from app.rewrite.llm_step import apply_llm_edits
from app.rewrite.redact import redact_for_llm
from app.rewrite.user_location import validate_location

from engine_helpers import JD_JAVA, run  # isort: skip

TEXT = NO_ADDR.replace(
    "Wrote automated tests with pytest.", "Wrote automated tests with pytest for the Austin office."
)


def setup():  # type: ignore[no-untyped-def]
    doc, model, job, _ = run(TEXT, JD_JAVA)
    loc = validate_location(lin("Austin", "TX"), doc, NOW)
    res = generate_draft(doc, model, job, user_location=loc)
    assert res.ok and res.draft is not None
    return doc, model, job, res, loc


def test_prompt_never_contains_city_or_region() -> None:
    doc, model, job, res, loc = setup()
    comp = FakeCompleter(lambda p: edits())
    apply_llm_edits(res, doc, model, job, comp, user_location=loc)
    assert comp.prompts  # the LLM was called with other bullets
    for p in comp.prompts:
        assert "Austin" not in p and ", TX" not in p and "user_contact" not in p


def test_payload_masks_the_city_and_locks_the_item() -> None:
    doc, model, _job, res, loc = setup()
    assert res.draft is not None
    pay = redact_for_llm(model, res.draft, doc, loc)
    hit = [i for i in pay.items if "[ADDRESS]" in i.text]
    assert hit and all(i.locked for i in hit)
    assert all("Austin" not in i.text for i in pay.items)
    assert not any(i.id for i in pay.items if i.id == next(
        x.id for x in res.draft.items if x.op == "user_contact"
    ))  # fmt: skip


def test_llm_edit_that_adds_the_city_is_rejected() -> None:
    doc, model, job, res, loc = setup()
    comp = FakeCompleter()
    b = next(
        i for i in res.draft.items if i.role == "bullet" and i.op == "keep" and "Docker" in i.text
    )  # type: ignore[union-attr]
    comp.answer = lambda p: edits((b.id, b.text.rstrip(".") + " in Austin."))
    out = apply_llm_edits(res, doc, model, job, comp, user_location=loc)
    assert out.accepted == 0 and out.rejected >= 1
