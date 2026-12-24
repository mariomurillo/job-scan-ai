"""Word-range condensing (plan 17b): delegates to `length`. Every drop is a pending change."""

from app.rewrite.config import WORDS_MAX
from app.rewrite.length import plan_drops, words_of
from app.schemas import ResumeDraft, ResumeModel


def condense(draft: ResumeDraft, model: ResumeModel, weights: dict[str, float]) -> list[str]:
    """Drop irrelevant bullets until the draft has at most WORDS_MAX words. Returns change ids."""
    return plan_drops(draft, model, weights, lambda d: words_of(d) <= WORDS_MAX)
