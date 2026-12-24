"""Match rate computation from skill matches and check results."""

from app.nlp.taxonomy import taxonomy_version
from app.schemas import (
    CheckResult,
    JobAnalysis,
    ScoreBand,
    ScoreBreakdown,
    ScoreComponent,
    SkillMatch,
)

from .weights import (
    BANDS,
    CHECK_SCORES,
    COMPONENT_WEIGHTS,
    CREDIT_DECIMALS,
    EDUCATION_CHECK_ID,
    EDUCATION_LEVELS,
    ENGINE_VERSION,
    MAX_RATE,
    ROUND_HALF,
    SKILL_COMPONENTS,
    TITLE_CHECK_ID,
    TITLE_MATCH_SCORES,
)


def _skill_score(skills: list[SkillMatch], category: str) -> tuple[float, bool]:
    pool = [s for s in skills if s.category == category and not s.excluded]
    if not pool:
        return 0.0, False
    total = sum(s.importance for s in pool)
    if total <= 0:
        return 0.0, False
    return sum(s.importance * s.credit for s in pool) / total, True


def _check_score(checks: list[CheckResult], check_id: str) -> tuple[float, bool]:
    for c in checks:
        if c.id == check_id and c.status != "info":
            return CHECK_SCORES.get(c.status, 0.0), True
    return 0.0, False


def _title_score(checks: list[CheckResult]) -> tuple[float, bool]:
    """Graded by `details.match`; saved reports without it fall back to the check status."""
    for c in checks:
        if c.id == TITLE_CHECK_ID and c.status != "info":
            match = c.details.get("match")
            if match in TITLE_MATCH_SCORES:
                return TITLE_MATCH_SCORES[match], True
            return CHECK_SCORES.get(c.status, 0.0), True
    return 0.0, False


def band_for(rate: int) -> ScoreBand:
    for threshold, name in BANDS:
        if rate >= threshold:
            return name  # type: ignore[return-value]
    return "low"


def compute_match_rate(
    skills: list[SkillMatch], checks: list[CheckResult], job: JobAnalysis
) -> tuple[int, ScoreBand, ScoreBreakdown]:
    raw: dict[str, tuple[float, bool]] = {}
    for key, category in SKILL_COMPONENTS.items():
        raw[key] = _skill_score(skills, category)
    raw["job_title"] = _title_score(checks)
    if job.education.required_level in EDUCATION_LEVELS and job.education.strength == "required":
        raw["education"] = _check_score(checks, EDUCATION_CHECK_ID)
    else:
        raw["education"] = (0.0, False)

    components: list[ScoreComponent] = []
    total_w = 0.0
    acc = 0.0
    for key, weight in COMPONENT_WEIGHTS.items():
        score, applicable = raw[key]
        if applicable:
            total_w += weight
            acc += weight * score
        components.append(
            ScoreComponent(
                key=key,
                weight=weight,
                score=round(score, CREDIT_DECIMALS) if applicable else 0.0,
                applicable=applicable,
            )
        )
    rate = 0
    if total_w > 0:
        rate = int(round(MAX_RATE * acc / total_w, 9) + ROUND_HALF)
    rate = max(0, min(MAX_RATE, rate))
    breakdown = ScoreBreakdown(
        components=components,
        engine_version=ENGINE_VERSION,
        taxonomy_version=taxonomy_version(),
    )
    return rate, band_for(rate), breakdown
