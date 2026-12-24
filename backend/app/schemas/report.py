from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.check import CheckResult
from app.schemas.common import AppStatus, ScoreBand, SourceType
from app.schemas.match import ScoreBreakdown, SkillMatch


class GroupSummary(BaseModel):
    group: Literal["searchability", "hard_skills", "soft_skills", "recruiter", "formatting"]
    total: int
    issues: int


class ScanReport(BaseModel):
    id: str
    created_at: datetime
    parent_scan_id: str | None = None
    resume_id: str
    job_title: str | None = None
    company: str | None = None
    status: AppStatus = "saved"
    match_rate: int = Field(ge=0, le=100)
    band: ScoreBand
    score_breakdown: ScoreBreakdown
    skills: list[SkillMatch] = Field(default_factory=list)
    checks: list[CheckResult] = Field(default_factory=list)
    group_summary: list[GroupSummary] = Field(default_factory=list)
    resume_text: str
    job_text: str
    resume_source_type: SourceType
    excluded_skills: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
