from typing import Literal

SourceType = Literal["pdf", "docx", "text"]
SkillCategory = Literal["hard", "soft", "other"]
CheckStatus = Literal["pass", "warn", "fail", "info"]
CheckGroup = Literal["searchability", "recruiter", "formatting"]
ScoreBand = Literal["low", "medium", "high"]
SectionKind = Literal[
    "contact",
    "summary",
    "experience",
    "education",
    "skills",
    "projects",
    "certifications",
    "other",
]
DegreeLevel = Literal["none", "associate", "bachelor", "master", "doctorate"]
SeniorityLevel = Literal[
    "intern", "junior", "mid", "senior", "lead", "manager", "director", "executive", "unknown"
]
AppStatus = Literal["saved", "applied", "interviewing", "offer", "rejected"]
