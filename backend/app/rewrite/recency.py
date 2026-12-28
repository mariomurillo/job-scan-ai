"""Plan 19c: recency order of experience entries when some were promoted. Pure.

`model.experience` is in DOCUMENT order. The engine's trimming and the LLM step assume
most-recent-first; `recency_ids` gives that order without touching the model or the output.
"""

from app.checks.dates import date_ranges
from app.rewrite.facts import extract_facts
from app.rewrite.normalize import squash
from app.schemas import ExperienceEntry, ResumeModel


def _range(model: ResumeModel, e: ExperienceEntry) -> tuple[int, int] | None:
    sp = model.spans.get(e.dates or "")
    if sp is None:
        return None
    ranges = date_ranges(squash(sp.text))
    if not ranges:
        return None
    best = max(ranges, key=lambda r: (r[1], r[0]))
    return best[1], best[0]


def _end(model: ResumeModel, e: ExperienceEntry) -> int | None:
    rng = _range(model, e)
    return rng[0] if rng is not None else None


def is_current_entry(model: ResumeModel, entry_id: str | None) -> bool:
    """True when `entry_id` has a dates span ending at Present / Currently / Ongoing."""
    if not entry_id:
        return False
    entry = next((e for e in model.experience if e.id == entry_id), None)
    if entry is None or not entry.dates:
        return False
    sp = model.spans.get(entry.dates)
    if sp is None:
        return False
    return "present" in extract_facts(squash(sp.text)).dates


def chronological_entry_ids(model: ResumeModel) -> list[str]:
    """All entries sorted reverse-chronologically by (-end, -start, original_index).

    Dated entries (including `promoted=True`) sort descending by end then start date; undated
    entries stay anchored in relative order after their nearest preceding dated entry (or at
    the end if no dated entry preceded them).
    """
    entries = model.experience
    if not entries:
        return []
    dated: list[tuple[int, int, int, str]] = []
    undated: list[tuple[int, str, str | None]] = []
    last_dated_id: str | None = None
    for idx, e in enumerate(entries):
        rng = _range(model, e)
        if rng is not None:
            dated.append((rng[0], rng[1], idx, e.id))
            last_dated_id = e.id
        else:
            undated.append((idx, e.id, last_dated_id))
    if not dated:
        return [e.id for e in entries]
    dated.sort(key=lambda t: (-t[0], -t[1], t[2]))
    order: list[str] = [eid for _, _, _, eid in dated]
    anchored_count: dict[str, int] = {}
    for _, eid, anchor in undated:
        if anchor is None:
            order.append(eid)
        else:
            pos = order.index(anchor) + 1 + anchored_count.get(anchor, 0)
            order.insert(pos, eid)
            anchored_count[anchor] = anchored_count.get(anchor, 0) + 1
    return order


def recency_ids(model: ResumeModel) -> list[str]:
    """Entry ids, most recent first. Without promoted entries: the list order, unchanged."""
    if not any(e.promoted for e in model.experience):
        return [e.id for e in model.experience]
    order = [e for e in model.experience if not e.promoted]
    for p in (e for e in model.experience if e.promoted):
        p_end = _end(model, p)
        at = len(order)
        if p_end is not None:
            for i, e in enumerate(order):
                if e.promoted:
                    continue
                end = _end(model, e)
                if end is not None and end < p_end:
                    at = i
                    break
        order.insert(at, p)
    return [e.id for e in order]
