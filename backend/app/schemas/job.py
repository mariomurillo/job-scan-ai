from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import DegreeLevel, SeniorityLevel, SkillCategory


class JobSkill(BaseModel):
    canonical: str
    display: str
    category: SkillCategory
    aliases: list[str] = Field(default_factory=list)
    jd_count: int
    jd_spans: list[tuple[int, int]] = Field(default_factory=list)
    importance: float = Field(ge=0.5, le=1.0)
    in_required_section: bool = False


class EducationReq(BaseModel):
    required_level: DegreeLevel = "none"
    strength: Literal["required", "preferred", "unclear"] = "required"
    evidence: str | None = None
    fields: list[str] = Field(default_factory=list)


class SeniorityReq(BaseModel):
    level: SeniorityLevel = "unknown"
    min_years: int | None = None
    evidence: str | None = None


class JobAnalysis(BaseModel):
    text: str
    job_title: str | None = None
    job_title_source: Literal["user", "detected", "none"] = "none"
    company: str | None = None
    skills: list[JobSkill] = Field(default_factory=list)
    education: EducationReq = Field(default_factory=EducationReq)
    seniority: SeniorityReq = Field(default_factory=SeniorityReq)
    warnings: list[str] = Field(default_factory=list)
