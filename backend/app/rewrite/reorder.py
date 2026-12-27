"""Steps 5 and 6: reorder skills within their group and bullets within their entry."""

from app.rewrite.builder import Builder
from app.rewrite.explain import REASON_REORDER_BULLETS, REASON_REORDER_SKILLS
from app.rewrite.hygiene import skill_groups
from app.rewrite.relevance import (
    JobRelevanceScorer,
    WeightsLike,
    exact_canonicals,
    order_by_relevance,
)
from app.schemas import DraftItem


def _matched_kws(text: str, weights: WeightsLike) -> list[str]:
    if isinstance(weights, JobRelevanceScorer):
        return weights.matched_keywords(text)
    return sorted(c for c in exact_canonicals(text) if c in weights)


def _apply(
    b: Builder, slots: list[int], order: list[int], *, skill: bool, weights: WeightsLike
) -> None:
    """Permute the items sitting in `slots` (list positions) following `order`."""
    group = [b.items[p] for p in slots]
    new = [group[i] for i in order]
    if [g.id for g in new] == [g.id for g in group]:
        return
    moved: list[DraftItem] = []
    for pos, it in zip(slots, new, strict=True):
        b.items[pos] = it
    for old, it in zip(group, new, strict=True):
        if old.id != it.id:
            if it.op == "keep":
                it.op, it.decision = "reorder", "pending"
                it.reason = REASON_REORDER_SKILLS if skill else REASON_REORDER_BULLETS
                moved.append(it)
            elif it.op == "reorder":
                moved.append(it)
    if not moved:
        return
    kws = _matched_kws(" ".join(i.text for i in moved), weights)
    b.add_change(
        op="reorder",
        item_ids=[i.id for i in moved],
        sources=[s for i in moved for s in i.sources],
        before=group[0].text,
        after=new[0].text,
        keywords=kws,
        reason=REASON_REORDER_SKILLS if skill else REASON_REORDER_BULLETS,
        decision="pending",
    )


def reorder_bullets(b: Builder, weights: WeightsLike) -> None:
    for e in b.model.experience:
        slots = [
            p
            for p, i in enumerate(b.items)
            if i.role == "bullet"
            and i.entry_id == e.id
            and i.op != "drop"
            and i.decision != "rejected"
        ]
        if len(slots) < 2:
            continue
        order = order_by_relevance([b.items[p].text for p in slots], weights)
        if order[0] == 0:  # only reorder when the first bullet changes
            continue
        _apply(b, slots, order, skill=False, weights=weights)


def reorder_skills(b: Builder, weights: WeightsLike) -> None:
    for g in skill_groups(b.items):
        if g.is_spoken or len(g.skill_indices) < 2:
            continue
        slots = g.skill_indices
        order = order_by_relevance([b.items[p].text for p in slots], weights, skill=True)
        if order != sorted(order):
            _apply(b, slots, order, skill=True, weights=weights)
