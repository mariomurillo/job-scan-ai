"""Plan 19c: recency order of experience entries when some were promoted. Pure.

`model.experience` is in DOCUMENT order. The engine's trimming and the LLM step assume
most-recent-first; `recency_ids` gives that order without touching the model or the output.
"""

from app.checks.dates import date_ranges
from app.rewrite.normalize import squash
from app.schemas import ExperienceEntry, ResumeModel


def _end(model: ResumeModel, e: ExperienceEntry) -> int | None:
    sp = model.spans.get(e.dates or "")
    if sp is None:
        return None
    ranges = date_ranges(squash(sp.text))
    return max(end for _, end in ranges) if ranges else None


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
