"""Single home for every scoring constant."""

from typing import Final

ENGINE_VERSION: Final = "1.1.0"
COMPONENT_WEIGHTS: Final[dict[str, float]] = {
    "hard_skills": 0.50,
    "job_title": 0.15,
    "education": 0.10,
    "soft_skills": 0.15,
    "other_keywords": 0.10,
}
FREQUENCY_BONUS: Final = 0.25
FREQUENCY_CAP: Final = 3
STEM_MATCH_FACTOR: Final = 0.85
BANDS: Final[list[tuple[int, str]]] = [(75, "high"), (50, "medium"), (0, "low")]

CREDIT_DECIMALS: Final = 4
MAX_RATE: Final = 100
ROUND_HALF: Final = 0.5
CHECK_SCORES: Final[dict[str, float]] = {"pass": 1.0, "warn": 0.5, "fail": 0.0}
TITLE_CHECK_ID: Final = "searchability.job_title_match"
EDUCATION_CHECK_ID: Final = "searchability.education_match"
EDUCATION_LEVELS: Final = ("associate", "bachelor", "master", "doctorate")
TITLE_MATCH_SCORES: Final[dict[str, float]] = {
    "exact": 1.0,
    "normalized": 0.8,
    "partial": 0.5,
    "none": 0.0,
}
SKILL_COMPONENTS: Final[dict[str, str]] = {
    "hard_skills": "hard",
    "soft_skills": "soft",
    "other_keywords": "other",
}
