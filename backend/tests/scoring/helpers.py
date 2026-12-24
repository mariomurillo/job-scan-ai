from typing import Any

from app.schemas import CheckResult, JobAnalysis, SkillMatch


def sm(canonical: str, category: str, importance: float, credit: float, **kw: Any) -> SkillMatch:
    return SkillMatch(
        canonical=canonical,
        display=canonical,
        category=category,  # type: ignore[arg-type]
        jd_count=1,
        resume_count=1 if credit else 0,
        matched=credit > 0,
        match_type="exact" if credit else "none",
        importance=importance,
        credit=credit,
        **kw,
    )


def chk(cid: str, status: str) -> CheckResult:
    return CheckResult(id=cid, group="searchability", title=cid, status=status, message="")  # type: ignore[arg-type]


def job(level: str = "none") -> JobAnalysis:
    return JobAnalysis(text="x", education={"required_level": level})  # type: ignore[arg-type]
