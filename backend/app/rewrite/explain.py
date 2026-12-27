"""Reason texts and honesty messages (plan 16c). Fixed templates; no computed claims."""

from app.rewrite.config import HIGH_SCORE, IMPROVED_MIN

DISCLAIMER = "This is our own estimate, not a guarantee for any applicant tracking system."

REASON_KEEP = "Copied from your resume."
REASON_HEADING = "Standard section name that applicant tracking systems recognise."
REASON_FORMAT = "Single-column plain layout that applicant tracking systems read reliably."
REASON_REORDER_BULLETS = "Bullets that mention skills from the job posting now come first."
REASON_REORDER_SKILLS = "Skills the job posting asks for now come first in their group."
REASON_SUMMARY = "Skills already in your resume, listed in your summary."
REASON_HEADLINE = "Your own job title, as written in your resume, shown under your name."
REASON_DUPLICATE = "Repeated skill entry; the same skill is already listed."
REASON_DROP_LENGTH = (
    "No skill from the job posting and no figure here; removing it brings the resume "
    "closer to 400-1,000 words."
)
REASON_DROP_PAGES = (
    "No skill from the job posting and no figure here; removing it helps the resume "
    "fit on two pages."
)
REASON_DROP_DUPLICATE_BULLET = "This bullet repeats an earlier one word for word."
REASON_DENSITY = (
    "Slightly tighter spacing so the resume fits on fewer pages. The text is not changed "
    "and the font stays at 10 pt or larger."
)
DENSITY_BEFORE = "Standard spacing (10.5 pt, 15 mm margins)"
DENSITY_AFTER = "Compact spacing (10 pt, 12.7 mm margins)"
ORDER_BEFORE = "non-standard section or chronological order"
ORDER_AFTER = "canonical ATS section and reverse-chronological order"
REASON_DROP = "No skill from the job posting is mentioned here and the draft is long."
REASON_HYGIENE = "Normalized technical spelling, phrasing, or lead-verb grammar."
REASON_INVERTED_METRIC = (
    "Possible inverted metric: increasing response time/latency means slower performance. "
    "Accept only if your optimization actually reduced it."
)


def imply_reason(anchor_display: str, why: str) -> str:
    return f"Your resume shows {anchor_display}. {why}"


def gap_suggestion(display: str, category: str) -> str:
    if category == "soft":
        return f"Only mention {display} if you can describe a real example."
    return f"Your resume does not show {display}. Only add it if you have this experience."


JOB_TITLE_GAP = "Your resume does not show this job title; we did not add it."


def message_for(code: str, before: int, after: int, missing: list[str]) -> str:
    miss = ", ".join(missing[:8])
    if code == "already_high":
        return f"Your resume is already well aligned ({before}). {DISCLAIMER}"
    if code == "improved":
        return f"The estimate goes from {before} to {after}. {DISCLAIMER}"
    if code == "small_gain":
        return (
            f"The improvement is small ({before} to {after}); the rest depends on skills "
            f"your resume does not show: {miss}. {DISCLAIMER}"
        )
    return (
        "We cannot raise the score without inventing information. "
        f"These requirements are missing from your resume: {miss}. {DISCLAIMER}"
    )


def code_for(before: int, after: int) -> str:
    if before >= HIGH_SCORE:
        return "already_high"
    if after - before >= IMPROVED_MIN:
        return "improved"
    if after - before >= 1:
        return "small_gain"
    return "no_gain"
