"""Attested bullets must survive rejection of an optional AI wording change."""

from fact18_helpers import DOC, JOB, MODEL, TF, gen, mk, text_of
from llm_helpers import FakeCompleter, data_of, edits

from app.rewrite.effective import effective_items
from app.rewrite.export import export_draft
from app.rewrite.llm_step import apply_llm_edits
from app.rewrite_api_schemas import RewritePatch
from app.services.rewrite_decisions import apply_patch


def test_rejecting_llm_user_fact_polish_reverts_to_verbatim_user_statement() -> None:
    fact = mk()
    result = gen([fact])
    bullet = next(i for i in result.draft.items if i.user_fact_id == fact.id)
    polish = "Also, " + TF
    provider = FakeCompleter(edits((bullet.id, polish)))
    outcome = apply_llm_edits(
        result, DOC, MODEL, JOB, provider, user_facts=[fact], compose_summary=False
    )
    sent = next(i for i in data_of(provider.prompts[0])["items"] if i["id"] == bullet.id)
    assert sent["text"] == TF and not sent["locked"]
    assert not {"entry_ids", "entry_fps", "attested", "user_fact_id"} & sent.keys()
    draft = outcome.result.draft
    assert draft is not None and outcome.accepted == 1
    change = next(c for c in draft.changes if c.after == polish)
    assert change.decision == "pending"
    assert TF in text_of(draft, [fact]) and polish not in text_of(draft, [fact])
    for decision in ("accepted", "rejected"):
        patch = RewritePatch.model_validate(
            {"decisions": [{"change_id": change.id, "decision": decision}]}
        )
        reviewed = apply_patch(draft, patch, MODEL, JOB, allow_likely=False, user_facts=[fact])
        preview = text_of(reviewed, [fact])
        assert preview.count(TF) == 1 and (polish in preview) == (decision == "accepted")
        reviewed.items = effective_items(reviewed.items, MODEL, [fact], JOB)
        exported = export_draft(reviewed, MODEL, "txt", "review").data.decode()
        assert exported.count(TF) == 1 and (polish in exported) == (decision == "accepted")
