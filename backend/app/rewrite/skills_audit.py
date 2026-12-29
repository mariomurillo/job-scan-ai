"""Deterministic audit for Technical Skills lacking Experience/Projects backing."""

import re
from collections.abc import Sequence

from pydantic import BaseModel

from app.rewrite.facts import extract_facts
from app.schemas import Change, DraftItem


class UnbackedSkill(BaseModel):
    item_id: str
    text: str
    change_id: str | None = None
    user_fact_id: str | None = None


def _word_match(needle_cf: str, haystack_cf: str) -> bool:
    pattern = r"(?<!\w)" + re.escape(needle_cf) + r"(?!\w)"
    return re.search(pattern, haystack_cf) is not None


def find_unbacked_skills(
    items: Sequence[DraftItem],
    changes: Sequence[Change],
) -> list[UnbackedSkill]:
    """Return active skill items with no backing in Experience, Projects, or Tech Stack."""
    skill_items = [
        i
        for i in items
        if i.section == "skills"
        and i.role == "skill"
        and i.decision != "rejected"
        and i.text.strip()
    ]
    if not skill_items:
        return []

    exp_parts = [
        i.text
        for i in items
        if i.decision != "rejected"
        and i.text
        and (i.section in {"experience", "projects"} or i.role in {"bullet", "entry_tech_stack"})
    ]
    if not exp_parts:
        return []

    exp_text = "\n".join(exp_parts)
    exp_cf = exp_text.casefold()
    exp_skills = set(extract_facts(exp_text).skills)

    change_by_item: dict[str, str] = {}
    for ch in changes:
        if ch.op in {"user_fact", "imply", "surface"} and ch.decision != "rejected":
            for iid in ch.item_ids:
                change_by_item.setdefault(iid, ch.id)

    seen: set[str] = set()
    unbacked: list[UnbackedSkill] = []
    for item in skill_items:
        text = item.text.strip()
        key = text.casefold()
        if key in seen:
            continue
        seen.add(key)

        item_skills = set(extract_facts(text).skills)
        if item_skills and (item_skills & exp_skills):
            continue
        if _word_match(key, exp_cf):
            continue
        if "(" in text:
            base = text.split("(", 1)[0].strip().casefold()
            if len(base) >= 2 and _word_match(base, exp_cf):
                continue

        unbacked.append(
            UnbackedSkill(
                item_id=item.id,
                text=text,
                change_id=change_by_item.get(item.id),
                user_fact_id=item.user_fact_id,
            )
        )

    return unbacked
