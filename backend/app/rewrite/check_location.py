"""Checker rules for the user-confirmed location (plan 17a)."""

import re

from app.rewrite.normalize import squash
from app.rewrite.user_location import location_text
from app.schemas import DraftItem, ResumeModel, UserLocation
from app.schemas.rewrite import Violation


def _v(item: DraftItem, code: str, msg: str) -> Violation:
    return Violation(item_id=item.id, code=code, message=msg)


def contact_rules(item: DraftItem, loc: UserLocation | None) -> list[Violation]:
    """A `user_contact` item is attributed to the user: its text is exactly the confirmed one."""
    ok = (
        loc is not None
        and item.origin == "user"
        and item.role == "contact"
        and item.text == location_text(loc)
        and not item.sources
        and item.implication is None
        and item.user_fact_id is None
    )
    return [] if ok else [_v(item, "user_contact_mismatch", "text is not the confirmed location")]


def duplicate_rules(items: list[DraftItem]) -> list[Violation]:
    live = [i for i in items if i.op == "user_contact"]
    return [_v(i, "user_contact_duplicate", "only one location is allowed") for i in live[1:]]


def reuse_rules(item: DraftItem, model: ResumeModel, loc: UserLocation | None) -> list[Violation]:
    """Engine/LLM text never contains the confirmed city as new text (a `keep` copies a source)."""
    if loc is None or item.op in ("keep", "user_contact"):
        return []
    src = " ".join(model.spans[s].text for s in item.sources if s in model.spans)
    for needle in (location_text(loc), loc.city):
        pat = re.compile(r"(?<!\w)" + re.escape(needle) + r"(?!\w)", re.IGNORECASE)
        if pat.search(squash(item.text)) and not pat.search(src):
            return [_v(item, "user_fact_reused", "engine item repeats the user's location")]
    return []
