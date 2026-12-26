"""Plans 17b/17c2: deterministic bullet drops for word count and page fit. Pure.

Only engine bullets with no job skill and no figure, and exact duplicate bullets, can be
dropped. Every drop is a pending `drop` change the user can reject (the bullet comes back).
"""

from collections.abc import Callable

from app.parsing.clean import clean_text, count_words
from app.rewrite.config import (
    MAX_LENGTH_DROPS,
    MIN_BULLETS_PER_ENTRY,
    PROTECTED_RECENT_ENTRIES,
    WORDS_MAX,
)
from app.rewrite.explain import REASON_DROP_DUPLICATE_BULLET, REASON_DROP_LENGTH, REASON_KEEP
from app.rewrite.normalize import squash
from app.rewrite.recency import recency_ids
from app.rewrite.relevance import bullet_relevance
from app.schemas import Change, DraftItem, ResumeDraft, ResumeModel

Fits = Callable[[ResumeDraft], bool]


def measure(text: str) -> int:
    """The same count a re-scan computes: parse_resume cleans the text, then count_words."""
    return count_words(clean_text(text))


def plain_text(items: list[DraftItem]) -> str:
    """Text of the live (not dropped, not rejected) items, as `render_text` lays it out."""
    lines = [
        ("- " if i.role == "bullet" else "") + i.text.strip()
        for i in items
        if i.decision != "rejected" and i.op != "drop" and i.text.strip()
    ]
    return "\n".join(lines) + "\n"


def words_of(draft: ResumeDraft) -> int:
    return measure(plain_text(draft.items))


def _protected_spans(draft: ResumeDraft) -> set[str]:
    out: set[str] = set()
    for it in draft.items:
        if it.op in ("compose_summary", "surface", "imply"):
            out.update(it.sources)
            if it.implication:
                out.update(it.implication.anchor_spans)
    for imp in draft.implied:
        out.update(imp.evidence.spans)
    return out


def _droppable(it: DraftItem) -> bool:
    return (
        it.role == "bullet"
        and it.origin == "engine"
        and it.op in ("keep", "reorder")
        and it.decision != "rejected"
        and bool(it.sources)
        and bool(it.text.strip())
    )


def _live_bullets(draft: ResumeDraft, entry: str | None) -> int:
    return sum(
        1
        for i in draft.items
        if i.role == "bullet"
        and i.entry_id == entry
        and i.op != "drop"
        and i.decision != "rejected"
    )


def _do_drop(draft: ResumeDraft, it: DraftItem, reason: str, taken: set[str]) -> str:
    cid = f"c_drop_{it.id}"
    before = it.text
    for ch in list(draft.changes):  # a rejected reorder must not resurrect a dropped bullet
        if ch.op == "reorder" and it.id in ch.item_ids:
            ch.item_ids = [x for x in ch.item_ids if x != it.id]
            if not ch.item_ids:
                draft.changes.remove(ch)
    it.op, it.text, it.decision, it.reason = "drop", "", "pending", reason
    draft.dropped.extend(s for s in it.sources if s not in draft.dropped)
    draft.changes.append(
        Change(id=cid, op="drop", item_ids=[it.id], before=before, sources=list(it.sources),
               reason=reason, decision="pending")
    )  # fmt: skip
    taken.add(it.id)
    return cid


def _duplicates(draft: ResumeDraft) -> list[DraftItem]:
    seen: set[str] = set()
    out: list[DraftItem] = []
    for it in draft.items:
        if it.role != "bullet" or it.op == "drop" or it.decision == "rejected":
            continue
        key = squash(it.text).casefold()
        if not key:
            continue
        if key in seen and _droppable(it):
            out.append(it)
        seen.add(key)
    return out


def _by_relevance(
    draft: ResumeDraft, model: ResumeModel, weights: dict[str, float]
) -> list[DraftItem]:
    guard = _protected_spans(draft)
    ids = recency_ids(model)
    old_first = list(reversed(ids))
    recent = set(ids[:PROTECTED_RECENT_ENTRIES])
    out: list[DraftItem] = []
    for protected_pass in (False, True):
        for eid in old_first:
            if (eid in recent) != protected_pass:
                continue
            for it in reversed([i for i in draft.items if i.entry_id == eid]):
                if not _droppable(it) or set(it.sources) & guard:
                    continue
                if bullet_relevance(it.text, weights) == 0:
                    out.append(it)
    return out


def plan_drops(
    draft: ResumeDraft,
    model: ResumeModel,
    weights: dict[str, float],
    fits: Fits,
    reason: str = REASON_DROP_LENGTH,
    already: int = 0,
) -> list[str]:
    """Drop bullets one by one until `fits(draft)`. Returns the new change ids (in order)."""
    ids: list[str] = []
    if fits(draft):
        return ids
    taken: set[str] = set()
    queue = [(d, REASON_DROP_DUPLICATE_BULLET) for d in _duplicates(draft)]
    queue += [(c, reason) for c in _by_relevance(draft, model, weights)]
    for it, why in queue:
        if it.id in taken or already + len(ids) >= MAX_LENGTH_DROPS:
            continue
        if _live_bullets(draft, it.entry_id) - 1 < MIN_BULLETS_PER_ENTRY:
            continue
        ids.append(_do_drop(draft, it, why, taken))
        if fits(draft):
            break
    return ids


def undo_drops(draft: ResumeDraft, change_ids: list[str], keep: int = 0) -> None:
    """Take the last drops back (guard against lowering the score). Restores the exact item."""
    for cid in reversed(change_ids[keep:]):
        ch = next((c for c in draft.changes if c.id == cid), None)
        if ch is None:
            continue
        it = next(i for i in draft.items if i.id == ch.item_ids[0])
        it.op, it.text, it.decision, it.reason = "keep", ch.before or "", "accepted", REASON_KEEP
        draft.dropped = [s for s in draft.dropped if s not in ch.sources]
        draft.changes.remove(ch)


def default_fits(target: int = WORDS_MAX) -> Fits:
    return lambda d: words_of(d) <= target
