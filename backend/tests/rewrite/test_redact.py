from llm_helpers import FakeCompleter, edits, go, keep_bullet, setup

from app.rewrite.redact import redact_for_llm, restore

COMPANIES = ["Orbit Systems", "Lumen Works"]


def test_prompt_has_no_contact_company_or_dates() -> None:
    doc, model, job, res = setup()
    comp = FakeCompleter(edits())
    go(doc, model, job, res, comp)
    prompt = comp.prompts[0]
    for secret in ["Alex", "Sample", "alex.sample", "555", "Denver", "Orbit", "Lumen"]:
        assert secret not in prompt
    for span in model.spans.values():
        if span.kind in ("entry_dates", "entry_location", "contact", "name", "entry_company"):
            assert span.text not in prompt
    assert "Riverside" not in prompt and "Jan 2020" not in prompt


def test_only_bullets_and_summary_sent_and_ids_known() -> None:
    doc, model, job, res = setup()
    pay = redact_for_llm(model, res.draft, doc)
    roles = {i.role for i in res.draft.items if i.id in {p.id for p in pay.items}}
    assert roles <= {"bullet", "summary"} and pay.items


def test_company_inside_bullet_is_placeholder_and_roundtrips() -> None:
    text = "Alex Sample\n\nEXPERIENCE\nEngineer, Orbit Systems, 2018 - 2020\n"
    text += "- Supported Orbit Systems customers with Python tooling.\n"
    text += "- Wrote clear documentation for Python scripts.\n\nSKILLS\nPython, SQL\n"
    text += "Worked on many deliveries with the team every week. " * 6
    doc, model, job, res = setup(text)
    pay = redact_for_llm(model, res.draft, doc)
    sent = " ".join(i.text for i in pay.items)
    assert "Orbit" not in sent and "[COMPANY_1]" in sent
    assert restore("at [COMPANY_1] now", pay.companies) == "at Orbit Systems now"


def test_restore_unknown_marker_untouched() -> None:
    assert restore("[COMPANY_9]", {"[COMPANY_1]": "X"}) == "[COMPANY_9]"


def test_user_facts_and_locked_not_editable() -> None:
    doc, model, job, res = setup()
    pay = redact_for_llm(model, res.draft, doc)
    editable = {i.id for i in pay.editable}
    bullet = keep_bullet(res)
    assert bullet.id in editable or bullet.id not in {i.id for i in pay.items}
    for it in res.draft.items:
        if it.op != "keep":
            assert it.id not in editable
