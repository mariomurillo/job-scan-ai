"""Turn confirmed user facts into draft items and changes (plan 16c2 / Phase 2). Pure."""

from collections.abc import Sequence

from app.rewrite.confirmable import job_skill
from app.rewrite.explain import REASON_HEADING, REASON_HYGIENE
from app.rewrite.hygiene import find_skill_insert_slot, normalize_user_bullet
from app.rewrite.recency import is_current_entry
from app.schemas import Change, DraftItem, ResumeDraft, ResumeModel, UserFact
from app.schemas.job import JobAnalysis

REASON = "You confirmed this is true; it is not in your original resume."


def fact_text(fact: UserFact, job: JobAnalysis | None) -> str | None:
    """The exact text a fact may render as, recomputed from the job (never from stored JSON)."""
    if fact.target == "bullet":
        return fact.statement or ""
    sk = job_skill(job, fact.canonical) if job is not None else None
    return sk.display if sk is not None else None


def _insert_at(items: list[DraftItem], fact: UserFact, text: str) -> tuple[int, str | None] | None:
    if fact.target == "skills":
        return find_skill_insert_slot(items, fact.canonical, text)
    eid = fact.entry_ids[0] if fact.entry_ids else None
    if not eid:
        return None
    # Place bullets AFTER header/bullet items and BEFORE any entry_tech_stack of the same entry.
    pos = [n for n, i in enumerate(items) if i.entry_id == eid and i.role != "entry_tech_stack"]
    if not pos:
        pos = [n for n, i in enumerate(items) if i.entry_id == eid]
    return (pos[-1] + 1, None) if pos else None


def add_user_facts(
    draft: ResumeDraft, facts: Sequence[UserFact], job: JobAnalysis | None, model: ResumeModel
) -> ResumeDraft:
    """Append each fact into the matching skill category / last bullet of its entry."""
    if not facts:
        return draft
    next_num = 1 + max((int(i.id[1:]) for i in draft.items if i.id[1:].isdigit()), default=0)
    items, changes, gaps = list(draft.items), list(draft.changes), list(draft.gaps)
    for f in facts:
        text = fact_text(f, job)
        if text is None:
            continue
        slot = _insert_at(items, f, text)
        if slot is None:
            continue  # skill gone from the job / no section or entry to attach to
        at, new_label = slot
        bullet = f.target == "bullet"
        eid = f.entry_ids[0] if bullet and f.entry_ids else None
        if not bullet and new_label is not None:
            lid = f"d{next_num}"
            next_num += 1
            items.insert(
                at,
                DraftItem(
                    id=lid,
                    section="skills",
                    role="skill_group_label",
                    text=new_label,
                    op="normalize_heading",
                    decision="accepted",
                    reason=REASON_HEADING,
                ),
            )
            at += 1
        iid = f"d{next_num}"
        next_num += 1
        section = "skills" if not bullet else items[at - 1].section
        refined = (
            normalize_user_bullet(text, is_current=is_current_entry(model, eid)) if bullet else text
        )
        cleaned = refined != text
        items.insert(
            at,
            DraftItem(
                id=iid,
                section=section,
                entry_id=eid,
                role="bullet" if bullet else "skill",
                text=refined,
                op="rephrase" if cleaned else "user_fact",
                origin="engine" if cleaned else "user",
                user_fact_id=f.id,
                decision="pending" if cleaned else "accepted",
                reason=REASON_HYGIENE if cleaned else REASON,
            ),
        )
        changes.append(
            Change(
                id=f"c_{f.id}",
                op="user_fact",
                item_ids=[] if cleaned else [iid],
                after=text,
                keywords=[f.canonical],
                reason=REASON,
                decision="accepted",
            )
        )
        if cleaned:
            changes.append(
                Change(
                    id=f"c_hygiene_{f.id}",
                    op="rephrase",
                    item_ids=[iid],
                    before=text,
                    after=refined,
                    reason=REASON_HYGIENE,
                    decision="pending",
                )
            )
        gaps = [g for g in gaps if g.canonical != f.canonical]
    return draft.model_copy(update={"items": items, "changes": changes, "gaps": gaps})
