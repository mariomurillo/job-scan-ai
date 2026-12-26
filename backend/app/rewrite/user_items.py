"""Turn confirmed user facts into draft items and changes (plan 16c2). Pure."""

from collections.abc import Sequence

from app.rewrite.confirmable import job_skill
from app.schemas import Change, DraftItem, ResumeDraft, UserFact
from app.schemas.job import JobAnalysis

REASON = "You confirmed this is true; it is not in your original resume."


def fact_text(fact: UserFact, job: JobAnalysis | None) -> str | None:
    """The exact text a fact may render as, recomputed from the job (never from stored JSON)."""
    if fact.target == "bullet":
        return fact.statement or ""
    sk = job_skill(job, fact.canonical) if job is not None else None
    return sk.display if sk is not None else None


def _insert_at(items: list[DraftItem], fact: UserFact) -> int | None:
    if fact.target == "skills":
        pos = [n for n, i in enumerate(items) if i.role == "skill"]
    else:
        eid = fact.entry_ids[0] if fact.entry_ids else None
        pos = [n for n, i in enumerate(items) if eid and i.entry_id == eid]
    return pos[-1] + 1 if pos else None


def add_user_facts(
    draft: ResumeDraft, facts: Sequence[UserFact], job: JobAnalysis | None
) -> ResumeDraft:
    """Append each fact as the last skill / last bullet of its entry. Zero facts: no change."""
    if not facts:
        return draft
    n = 1 + max((int(i.id[1:]) for i in draft.items if i.id[1:].isdigit()), default=0)
    items, changes, gaps = list(draft.items), list(draft.changes), list(draft.gaps)
    for k, f in enumerate(facts):
        text = fact_text(f, job)
        at = _insert_at(items, f)
        if text is None or at is None:
            continue  # skill gone from the job / no section or entry to attach to
        iid = f"d{n + k}"
        bullet = f.target == "bullet"
        eid = f.entry_ids[0] if bullet and f.entry_ids else None
        items.insert(at, DraftItem(
            id=iid, section=items[at - 1].section, entry_id=eid,
            role="bullet" if bullet else "skill", text=text, op="user_fact",
            origin="user", user_fact_id=f.id, decision="accepted", reason=REASON,
        ))  # fmt: skip
        changes.append(Change(
            id=f"c_{f.id}", op="user_fact", item_ids=[iid], after=text,
            keywords=[f.canonical], reason=REASON, decision="accepted",
        ))  # fmt: skip
        gaps = [g for g in gaps if g.canonical != f.canonical]
    return draft.model_copy(update={"items": items, "changes": changes, "gaps": gaps})
