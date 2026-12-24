from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import SkillCategory


class SkillMatch(BaseModel):
    canonical: str
    display: str
    category: SkillCategory
    jd_count: int
    resume_count: int
    matched: bool
    match_type: Literal["exact", "stem", "none"]
    resume_spans: list[tuple[int, int]] = Field(default_factory=list)
    jd_spans: list[tuple[int, int]] = Field(default_factory=list)
    importance: float
    excluded: bool = False
    credit: float = Field(ge=0.0, le=1.0)


class ScoreComponent(BaseModel):
    key: str
    weight: float
    score: float
    applicable: bool = True


class ScoreBreakdown(BaseModel):
    components: list[ScoreComponent] = Field(default_factory=list)
    engine_version: str = "1.0.0"
    taxonomy_version: str = "2026.12-1"
