"""Relevance of bullets and skills against the job (plan 16c). Deterministic, no state."""

import re

from app.nlp.taxonomy import load_taxonomy
from app.schemas import JobAnalysis

_DIGIT = re.compile(r"\d")


def job_weights(job: JobAnalysis) -> dict[str, float]:
    return {s.canonical: s.importance for s in job.skills}


def exact_canonicals(text: str) -> set[str]:
    return {m.canonical for m in load_taxonomy().matcher.find(text) if m.match_type == "exact"}


def bullet_relevance(text: str, weights: dict[str, float]) -> float:
    """Sum of importance of the distinct job skills the bullet names, plus 0.1 for a number."""
    score = sum(weights.get(c, 0.0) for c in exact_canonicals(text))
    return round(score + (0.1 if _DIGIT.search(text) else 0.0), 6)


def skill_relevance(text: str, weights: dict[str, float]) -> float:
    return max((weights.get(c, 0.0) for c in exact_canonicals(text)), default=0.0)


def order_by_relevance(
    texts: list[str], weights: dict[str, float], *, skill: bool = False
) -> list[int]:
    """Indices sorted by relevance descending; stable (ties keep the original order)."""
    fn = skill_relevance if skill else bullet_relevance
    scores = [fn(t, weights) for t in texts]
    return sorted(range(len(texts)), key=lambda i: (-scores[i], i))
