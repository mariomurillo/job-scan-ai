"""Relevance of bullets and skills against the full JobAnalysis (plan 16c / Phase 3)."""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass

from app.checks import recruiter
from app.nlp.matcher import Matcher
from app.nlp.taxonomy import load_taxonomy
from app.rewrite.hygiene import normalize_tech_typos
from app.schemas import JobAnalysis
from app.scoring.weights import STEM_MATCH_FACTOR

_DIGIT = re.compile(r"\d")
_RANGE_REDUCTION_RE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:min(?:utes?)?|ms|s|sec(?:onds?)?|hours?|hrs?)\s*"
    r"(?:to|->|\u2192)\s*<?\s*\d+",
    re.IGNORECASE,
)
_ARCH_SIGNAL_RE = re.compile(
    r"\b(?:architect\w*|migrat\w*|rewrit\w*|rewrote|refactor\w*|integrat\w*|"
    r"observability|datadog|prometheus|grafana|throughput|latency|"
    r"high-volume|high-traffic|microservice\w*|distributed)\b",
    re.IGNORECASE,
)
_OTHER_WEIGHT = 0.35


@dataclass(frozen=True)
class BulletScore:
    total: float
    has_jd_match: bool
    metric_bonus: float
    arch_bonus: float

    @property
    def droppable(self) -> bool:
        return not self.has_jd_match and self.metric_bonus == 0.0


def _metric_bonus(text: str) -> float:
    if recruiter._has_result(text) or _RANGE_REDUCTION_RE.search(text):
        return 0.25
    if _DIGIT.search(text):
        return 0.10
    return 0.0


def _arch_bonus(text: str) -> float:
    return 0.08 if _ARCH_SIGNAL_RE.search(text) else 0.0


@dataclass(frozen=True)
class JobRelevanceScorer:
    """Compiled full-JD relevance scorer (taxonomy + LLM skills + stems + domain keywords)."""

    hard_soft_weights: dict[str, float]
    other_weights: dict[str, float]
    hard_soft_matcher: Matcher
    other_matcher: Matcher

    @classmethod
    def from_job(cls, job: JobAnalysis, excluded: Collection[str] = ()) -> JobRelevanceScorer:
        ex = set(excluded)
        tax = load_taxonomy()
        hs_weights: dict[str, float] = {}
        other_weights: dict[str, float] = {}
        hs_entries: list[tuple[str, list[str], list[str]]] = []
        other_entries: list[tuple[str, list[str], list[str]]] = []
        for s in job.skills:
            if s.canonical in ex:
                continue
            if s.category in ("hard", "soft"):
                hs_weights[s.canonical] = max(hs_weights.get(s.canonical, 0.0), s.importance)
                ci = list(
                    {a for a in s.aliases if a == a.lower()}
                    | {s.display.lower(), s.canonical.lower()}
                    | set(tax.credit_aliases.get(s.canonical, ()))
                )
                cs = [a for a in s.aliases if a != a.lower()]
                hs_entries.append((s.canonical, ci, cs))
            else:
                other_weights[s.canonical] = max(other_weights.get(s.canonical, 0.0), s.importance)
                aliases = list(
                    {s.display.lower(), s.canonical.lower(), *(a.lower() for a in s.aliases)}
                )
                other_entries.append((s.canonical, aliases, []))
        return cls(
            hard_soft_weights=hs_weights,
            other_weights=other_weights,
            hard_soft_matcher=Matcher(hs_entries, exact_only=tax.exact_only),
            other_matcher=Matcher(other_entries, stem_min_len=0, derivational=True),
        )

    def score_bullet(self, text: str) -> BulletScore:
        norm = normalize_tech_typos(text, tech_context=True)
        hs_hits = self.hard_soft_matcher.find(norm)
        h_exact = {
            m.canonical
            for m in hs_hits
            if m.match_type == "exact" and m.canonical in self.hard_soft_weights
        }
        h_stem = {
            m.canonical
            for m in hs_hits
            if m.match_type == "stem" and m.canonical in self.hard_soft_weights
        } - h_exact
        o_hits = {
            m.canonical for m in self.other_matcher.find(norm) if m.canonical in self.other_weights
        }
        hs_score = sum(self.hard_soft_weights[c] for c in h_exact) + sum(
            STEM_MATCH_FACTOR * self.hard_soft_weights[c] for c in h_stem
        )
        o_score = sum(_OTHER_WEIGHT * self.other_weights[k] for k in o_hits)
        b_metric = _metric_bonus(norm)
        b_arch = _arch_bonus(norm)
        total = round(hs_score + o_score + b_metric + b_arch, 6)
        return BulletScore(
            total=total,
            has_jd_match=bool(h_exact or h_stem or o_hits),
            metric_bonus=b_metric,
            arch_bonus=b_arch,
        )

    def score_skill(self, text: str) -> float:
        norm = normalize_tech_typos(text, tech_context=True)
        best = 0.0
        for m in self.hard_soft_matcher.find(norm):
            w = self.hard_soft_weights.get(m.canonical, 0.0)
            if w > 0:
                val = w if m.match_type == "exact" else STEM_MATCH_FACTOR * w
                if val > best:
                    best = val
        for m in self.other_matcher.find(norm):
            w = self.other_weights.get(m.canonical, 0.0)
            if w > 0:
                val = _OTHER_WEIGHT * w
                if val > best:
                    best = val
        return round(best, 6)

    def matched_keywords(self, text: str) -> list[str]:
        norm = normalize_tech_typos(text, tech_context=True)
        found = {
            m.canonical
            for m in self.hard_soft_matcher.find(norm)
            if m.canonical in self.hard_soft_weights
        }
        return sorted(found)


WeightsLike = JobRelevanceScorer | dict[str, float]


def job_weights(job: JobAnalysis) -> dict[str, float]:
    return {s.canonical: s.importance for s in job.skills}


def exact_canonicals(text: str) -> set[str]:
    norm = normalize_tech_typos(text, tech_context=True)
    return {m.canonical for m in load_taxonomy().matcher.find(norm) if m.match_type == "exact"}


def score_bullet_detail(text: str, weights: WeightsLike) -> BulletScore:
    if isinstance(weights, JobRelevanceScorer):
        return weights.score_bullet(text)
    norm = normalize_tech_typos(text, tech_context=True)
    hits = {c for c in exact_canonicals(norm) if c in weights}
    score = sum(weights[c] for c in hits)
    b_metric = _metric_bonus(norm)
    b_arch = _arch_bonus(norm)
    return BulletScore(
        total=round(score + b_metric + b_arch, 6),
        has_jd_match=bool(hits),
        metric_bonus=b_metric,
        arch_bonus=b_arch,
    )


def bullet_relevance(text: str, weights: WeightsLike) -> float:
    """Full-JD relevance score (taxonomy + LLM skills + stems + domain keywords + impact)."""
    return score_bullet_detail(text, weights).total


def skill_relevance(text: str, weights: WeightsLike) -> float:
    if isinstance(weights, JobRelevanceScorer):
        return weights.score_skill(text)
    return max((weights.get(c, 0.0) for c in exact_canonicals(text)), default=0.0)


def order_by_relevance(texts: list[str], weights: WeightsLike, *, skill: bool = False) -> list[int]:
    """Indices sorted by relevance descending; stable (ties keep the original order)."""
    fn = skill_relevance if skill else bullet_relevance
    scores = [fn(t, weights) for t in texts]
    return sorted(range(len(texts)), key=lambda i: (-scores[i], i))
