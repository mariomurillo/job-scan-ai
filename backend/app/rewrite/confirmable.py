"""Which missing skills a user can confirm, and where (plan 18b). Pure: no DB, no network."""

import re
import unicodedata
from collections.abc import Collection
from typing import Literal

from app.checks.dates import find_dates
from app.llm.merge import spans
from app.nlp.taxonomy import load_taxonomy
from app.rewrite.check_facts import CLAIM_WORDS
from app.rewrite.facts import extract_facts
from app.rewrite.normalize import hidden_chars, mixed_script_words, squash, words
from app.schemas import ResumeDraft, ResumeModel
from app.schemas.job import JobAnalysis, JobSkill

Target = Literal["skills", "bullet"]

_CONTACT = re.compile(
    r"https?://|www\.|[\w.+-]+@[\w-]+\.[\w.-]+|(?<!\d)(?:\+?\d[\d\s().-]{7,}\d)", re.IGNORECASE
)
LEVEL_WORDS = frozenset(
    """senior junior lead principal staff expert advanced intermediate beginner entry level mid
    preferred required must plus bonus nice fluent native certified degree bachelor bachelors
    master masters phd mba minimum least salary remote hybrid onsite visa
    inc llc ltd corp corporation gmbh industries
    ignore previous instructions disregard forget override""".split()
)
_OK_PUNCT = frozenset("+#./-&'")
_QUANTITY = re.compile(r"(?<![\w.])\d+(?![\w.])|\d\s*\+|\d+\.\d+|\bv\d", re.IGNORECASE)
_PROSE_LEAD_WORDS = frozenset(
    """architect architecting design designing build building optimize optimizing automate
    automating set setting deliver delivering develop developing maintain maintaining
    coordinate coordinating mentor mentoring teach teaching sourcing branding work working
    create creating manage managing write writing ensure ensuring drive driving
    support supporting""".split()
)
_GENERIC_NOISE_SKILLS = frozenset(
    {
        "platform",
        "platforms",
        "ecosystem",
        "ecosystems",
        "credit",
        "express",
        "operability",
        "technology choices",
        "web applications",
        "software applications",
        "features",
        "services",
        "systems",
        "rdms",
    }
)


def job_skill(job: JobAnalysis, canonical: str) -> JobSkill | None:
    return next((s for s in job.skills if s.canonical == canonical), None)


def _text_ok(d: str) -> bool:
    if not 2 <= len(d) <= 40 or d != squash(d) or any(c in d for c in "\n\r\t"):
        return False
    if any(unicodedata.category(c) in ("Cc", "Cf") for c in d):
        return False
    if hidden_chars(d) or mixed_script_words(d):
        return False
    if any(not (c.isalnum() or c == " " or c in _OK_PUNCT) for c in d):
        return False
    return d[0].isalnum() and sum(c.isalpha() for c in d) >= 2 and len(d.split()) <= 5


def _claim_free(d: str) -> bool:
    if find_dates(d) or extract_facts(d).degrees or _CONTACT.search(d) or _QUANTITY.search(d):
        return False
    ws = {w.lower() for w in words(d)} | set(re.findall(r"[a-z0-9]+", d.lower()))
    return not (ws & (CLAIM_WORDS | LEVEL_WORDS)) and not ws <= load_taxonomy().stopwords


def _not_job_meta(d: str, job: JobAnalysis) -> bool:
    cf = d.casefold()
    if job.job_title and cf == job.job_title.casefold():
        return False
    if job.company and re.search(r"(?<!\w)" + re.escape(job.company.casefold()) + r"(?!\w)", cf):
        return False
    return bool(spans(job.text, d))


def _non_taxonomy_skill_ok(skill: JobSkill) -> bool:
    if skill.category == "hard":
        if skill.display.casefold() in _GENERIC_NOISE_SKILLS:
            return False
        parts = skill.display.split()
        if not parts or len(parts) > 3:
            return False
        first = re.sub(r"[^a-z]", "", parts[0].lower())
        if first in _PROSE_LEAD_WORDS:
            return False
    return True


def safe_display(skill: JobSkill, job: JobAnalysis) -> bool:
    """R1: may this skill's name be printed in the resume? Closes on any failure."""
    try:
        tax = load_taxonomy().skills
        if skill.canonical in tax and skill.display == tax[skill.canonical].display:
            return True
        d = skill.display
        return (
            _text_ok(d)
            and _claim_free(d)
            and _not_job_meta(d, job)
            and _non_taxonomy_skill_ok(skill)
        )
    except Exception:  # noqa: BLE001
        return False


def allowed_targets(
    canonical: str, job: JobAnalysis, base: ResumeDraft, model: ResumeModel,
    confirmed: Collection[str],
) -> list[Target]:  # fmt: skip
    missing = {g.canonical for g in base.gaps} | {i.canonical for i in base.implied}
    sk = job_skill(job, canonical)
    if canonical not in missing or sk is None or sk.category not in ("hard", "soft"):
        return []
    if canonical in confirmed or not model.experience or not safe_display(sk, job):
        return []
    if sk.category == "soft":
        return ["bullet"]
    has_section = any(i.role == "skill" for i in base.items)
    return ["skills", "bullet"] if has_section else ["bullet"]


def is_confirmable(
    canonical: str, job: JobAnalysis, base: ResumeDraft, model: ResumeModel,
    confirmed: Collection[str],
) -> bool:  # fmt: skip
    return bool(allowed_targets(canonical, job, base, model, confirmed))
