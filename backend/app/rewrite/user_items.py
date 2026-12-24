"""Turn confirmed user facts into draft items and changes (plan 16c2). Pure."""

from collections.abc import Sequence

from app.nlp.taxonomy import load_taxonomy
from app.schemas import Change, DraftItem, ResumeDraft, UserFact

REASON = "You confirmed this is true; it is not in your original resume."


def fact_text(fact: UserFact) -> str:
    """The exact text a fact may render as (the checker compares against this)."""
    if fact.target == "bullet":
        return fact.statement or ""
    return load_taxonomy().skills[fact.canonical].display


def _insert_at(items: list[DraftItem], fact: UserFact) -> int | None:
    if fact.target == "skills":
        pos = [n for n, i in enumerate(items) if i.role == "skill"]
    else:
        pos = [n for n, i in enumerate(items) if i.entry_id == fact.entry_id and i.entry_id]
    return pos[-1] + 1 if pos else None


def add_user_facts(draft: ResumeDraft, facts: Sequence[UserFact]) -> ResumeDraft:
    """Append each fact as the last skill / last bullet of its entry. Zero facts: no change."""
    if not facts:
        return draft
    n = 1 + max((int(i.id[1:]) for i in draft.items if i.id[1:].isdigit()), default=0)
    items, changes, gaps = list(draft.items), list(draft.changes), list(draft.gaps)
    for k, f in enumerate(facts):
        at = _insert_at(items, f)
        if at is None:
            continue  # no skills section / entry items: nothing to attach to
        iid = f"d{n + k}"
        bullet = f.target == "bullet"
        items.insert(at, DraftItem(
            id=iid, section=items[at - 1].section, entry_id=f.entry_id,
            role="bullet" if bullet else "skill", text=fact_text(f), op="user_fact",
            origin="user", user_fact_id=f.id, decision="accepted", reason=REASON,
        ))  # fmt: skip
        changes.append(Change(
            id=f"c_{f.id}", op="user_fact", item_ids=[iid], after=fact_text(f),
            keywords=[f.canonical], reason=REASON, decision="accepted",
        ))  # fmt: skip
        gaps = [g for g in gaps if g.canonical != f.canonical]
    return draft.model_copy(update={"items": items, "changes": changes, "gaps": gaps})
