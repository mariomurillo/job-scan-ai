"""Effective view of a draft: a rejected item falls back to the original text (plan 16b2)."""

from app.rewrite.normalize import squash
from app.schemas import DraftItem, ResumeModel

ADDITIVE_OPS = frozenset({"surface", "compose_summary", "user_fact", "user_contact"})


def is_additive(item: DraftItem) -> bool:
    """True when the item adds text that does not exist in the source (rejecting removes it)."""
    if item.op in ADDITIVE_OPS:
        return True
    return item.op == "imply" and (
        item.implication is None or item.implication.form != "inline_paren"
    )


def effective_items(items: list[DraftItem], model: ResumeModel) -> list[DraftItem]:
    """Items as they would be rendered: rejected ones revert to a `keep` of their sources."""
    out: list[DraftItem] = []
    for it in items:
        if it.decision != "rejected":
            out.append(it)
        elif not is_additive(it) and it.sources and all(s in model.spans for s in it.sources):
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
