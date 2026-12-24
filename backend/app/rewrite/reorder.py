"""Steps 5 and 6: reorder skills within their group and bullets within their entry."""

from app.rewrite.builder import Builder
from app.rewrite.explain import REASON_REORDER_BULLETS, REASON_REORDER_SKILLS
from app.rewrite.relevance import exact_canonicals, order_by_relevance
from app.schemas import DraftItem


def _apply(
    b: Builder, slots: list[int], order: list[int], *, skill: bool, weights: dict[str, float]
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
            it.op, it.decision = "reorder", "pending"
            it.reason = REASON_REORDER_SKILLS if skill else REASON_REORDER_BULLETS
            moved.append(it)
    kws = sorted(c for c in exact_canonicals(" ".join(i.text for i in moved)) if c in weights)
    b.add_change(
        op="reorder", item_ids=[i.id for i in moved], sources=[s for i in moved for s in i.sources],
        before=group[0].text, after=new[0].text, keywords=kws,
        reason=REASON_REORDER_SKILLS if skill else REASON_REORDER_BULLETS, decision="pending",
    )  # fmt: skip


def reorder_bullets(b: Builder, weights: dict[str, float]) -> None:
    for e in b.model.experience:
        slots = [p for p, i in enumerate(b.items) if i.role == "bullet" and i.entry_id == e.id]
        if len(slots) < 2:
            continue
        order = order_by_relevance([b.items[p].text for p in slots], weights)
        if order[0] == 0:  # only reorder when the first bullet changes
            continue
        _apply(b, slots, order, skill=False, weights=weights)


def reorder_skills(b: Builder, weights: dict[str, float]) -> None:
    groups: list[list[int]] = []
    cur: list[int] | None = None
    for p, i in enumerate(b.items):
        if i.op == "drop":
            continue  # a dropped duplicate is not part of any group (it renders nothing)
        if i.role == "skill":
            if cur is None:
                cur = []
                groups.append(cur)
            cur.append(p)
        elif cur is not None and (i.role != "other" or i.section != "skills"):
            cur = None
        elif cur is not None and i.role == "other":
            cur = None  # a group label starts a new group
    for slots in groups:
        if len(slots) < 2:
            continue
        order = order_by_relevance([b.items[p].text for p in slots], weights, skill=True)
        if order != sorted(order):
            _apply(b, slots, order, skill=True, weights=weights)
