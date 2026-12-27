"""Effective view of a draft: a rejected item falls back to the original text (plan 16b2)."""

from collections.abc import Sequence

from app.rewrite.normalize import squash
from app.rewrite.user_items import fact_text
from app.schemas import DraftItem, JobAnalysis, ResumeModel, UserFact

ADDITIVE_OPS = frozenset({"surface", "compose_summary", "user_fact", "user_contact"})


def is_additive(item: DraftItem) -> bool:
    """True when the item adds text that does not exist in the source (rejecting removes it)."""
    if item.op in ADDITIVE_OPS:
        return True
    return item.op == "imply" and (
        item.implication is None or item.implication.form != "inline_paren"
    )


def effective_items(
    items: list[DraftItem],
    model: ResumeModel,
    user_facts: Sequence[UserFact] = (),
    job: JobAnalysis | None = None,
) -> list[DraftItem]:
    """Items as they would be rendered: rejected ones revert to their original/attested text."""
    by_fact = {f.id: f for f in user_facts} if user_facts else {}
    out: list[DraftItem] = []
    for it in items:
        if it.decision != "rejected":
            out.append(it)
            continue
        if it.user_fact_id is not None and it.op == "rephrase":
            f = by_fact.get(it.user_fact_id)
            txt = fact_text(f, job) if f is not None else None
            if txt is not None:
                out.append(
                    it.model_copy(
                        update={
                            "op": "user_fact",
                            "origin": "user",
                            "text": txt,
                            "implication": None,
                            "decision": "accepted",
                        }
                    )
                )
            continue
        if it.op == "compose_summary" and it.sources:
            summary_srcs = [
                s
                for s in it.sources
                if s in model.spans and model.spans[s].kind == "summary_sentence"
            ]
            if summary_srcs:
                text = squash(" ".join(model.spans[s].text for s in summary_srcs))
                out.append(
                    it.model_copy(
                        update={
                            "op": "keep",
                            "text": text,
                            "sources": summary_srcs,
                            "implication": None,
                            "decision": "accepted",
                            "origin": "engine",
                        }
                    )
                )
            continue
        if not is_additive(it) and it.sources and all(s in model.spans for s in it.sources):
            text = squash(" ".join(model.spans[s].text for s in it.sources))
            out.append(
                it.model_copy(
                    update={
                        "op": "keep",
                        "text": text,
                        "implication": None,
                        "decision": "accepted",
                        "origin": "engine",
                    }
                )
            )
    return out
