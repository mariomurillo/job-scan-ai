"""Which layout density an exported draft uses (plan 17c2). Never read from a stored value."""

from app.rewrite.config import DENSITY_CHANGE_ID
from app.rewrite.explain import DENSITY_AFTER, DENSITY_BEFORE
from app.schemas import ResumeDraft


def density_of(draft: ResumeDraft) -> str:
    """`compact` only for an accepted `c_density` change with the exact, untampered text."""
    ch = next((c for c in draft.changes if c.id == DENSITY_CHANGE_ID), None)
    ok = (
        ch is not None
        and ch.op == "normalize_format"
        and ch.decision == "accepted"
        and ch.before == DENSITY_BEFORE
        and ch.after == DENSITY_AFTER
        and not ch.item_ids
    )
    return "compact" if ok else "normal"
