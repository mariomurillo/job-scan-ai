"""User-confirmed facts (plan 16c2): structural validation and conversion to draft items."""

import re
import unicodedata
from collections.abc import Sequence

from app.checks.dates import find_dates
from app.errors import AppError
from app.nlp.stem import stem
from app.nlp.taxonomy import load_taxonomy
from app.rewrite.check_facts import _alias_stems
from app.rewrite.confirmable import _CONTACT, allowed_targets, job_skill
from app.rewrite.entry_fp import entry_fingerprint
from app.rewrite.fact_skills import mentions, other_missing_skills
from app.rewrite.facts import extract_facts
from app.rewrite.language import is_english
from app.rewrite.normalize import hidden_chars, vocab_stems, words
from app.schemas import ResumeDraft, ResumeModel, UserFact, UserFactIn
from app.schemas.job import JobAnalysis, JobSkill

DEFAULT_MAX_FACTS = 10
HARD_MAX_FACTS = 50  # absolute cap, not user-changeable
MAX_FACTS = DEFAULT_MAX_FACTS  # backwards-compatible alias
MAX_ENTRIES = 3
MIN_LEN, MAX_LEN = 20, 240
MAX_COMMAS = 12
_SENTENCES = re.compile(r"[.!?]\s+\S")
_VERBLESS_LEAD = re.compile(r"^(?:commitment|dedication|passion)\s+(?:to|for)\b", re.I)
_NOT_ALLOWED = "Dates, degrees and contact details can only come from your resume."


def _err(code: str, msg: str, status: int = 422, field: str | None = None,
         details: dict[str, object] | None = None) -> AppError:  # fmt: skip
    return AppError(code, msg, status, field, details)


def _format(st: str) -> None:
    bad = any(unicodedata.category(c) in ("Cc", "Cf") for c in st) or hidden_chars(st)
    if (
        not MIN_LEN <= len(st) <= MAX_LEN
        or bad
        or _SENTENCES.search(st.strip())
        or st.count(",") > MAX_COMMAS
    ):
        raise _err("fact_format", "Write one sentence of 20 to 240 characters.", field="statement")


def _check_statement(st: str, skill: JobSkill, job: JobAnalysis, model: ResumeModel) -> None:
    tax = load_taxonomy()
    if not mentions(st, skill):
        raise _err("fact_without_keyword", "Mention the skill in the sentence.", field="statement")
    f = extract_facts(st)
    if find_dates(st) or f.degrees or _CONTACT.search(st):
        raise _err("fact_not_allowed", _NOT_ALLOWED, field="statement")
    extra = other_missing_skills(st, skill, job, model)
    if extra:
        raise _err("fact_extra_skill", "Add one fact per skill.", field="statement",
                   details={"skills": extra})  # fmt: skip
    known = {w.lower() for p in model.facts.proper_nouns for w in p.split()}
    own = vocab_stems(" ".join([skill.display, *skill.aliases])) | _alias_stems({skill.canonical})
    for i, w in enumerate(words(st)):
        lw = w.lower()
        if i == 0 or not w[0].isupper() or lw in known or lw in tax.stopwords:
            continue
        if stem(lw) in own or stem(lw) in model.facts.tokens:
            continue
        raise _err("fact_new_entity", "Names must come from your resume.", field="statement",
                   details={"token": w})  # fmt: skip
    _format(st)
    if _VERBLESS_LEAD.match(st.strip()):
        raise _err(
            "fact_format", "Start the bullet with a concrete action verb.", field="statement"
        )
    if is_english(st).non_latin_ratio > 0.2:
        raise _err("fact_language", "Write the fact in English.", field="statement")


def _check_redundant_bullet(
    st: str, eid: str, base: ResumeDraft, existing: Sequence[UserFact]
) -> None:
    stems = vocab_stems(st)
    if len(stems) < 4:
        return
    base_bullets = [
        i.text for i in base.items if i.entry_id == eid and i.role == "bullet" and i.text
    ]
    fact_bullets = [
        f.statement for f in existing if f.target == "bullet" and eid in f.entry_ids and f.statement
    ]
    for cand in fact_bullets:
        other = vocab_stems(cand)
        if len(other) < 4:
            continue
        inter = len(stems & other)
        union = len(stems | other)
        if (union > 0 and inter / union >= 0.50) or (inter / len(stems) >= 0.70):
            raise _err(
                "fact_redundant_bullet",
                "This bullet closely repeats an existing bullet in the same experience. "
                "Describe a distinct action instead.",
                field="statement",
            )
    for cand in base_bullets:
        other = vocab_stems(cand)
        if len(other) < 4:
            continue
        inter = len(stems & other)
        union = len(stems | other)
        if union > 0 and inter / union >= 0.85:
            raise _err(
                "fact_redundant_bullet",
                "This bullet closely repeats an existing bullet in the same experience. "
                "Describe a distinct action instead.",
                field="statement",
            )


def _entries(inp: UserFactIn, model: ResumeModel) -> None:
    ids = inp.entry_ids
    if not ids:
        raise _err("fact_entry_required", "Choose the experience this belongs to.",
                   field="entry_ids")  # fmt: skip
    mx = 1 if inp.target == "bullet" else MAX_ENTRIES
    if len(ids) > mx or len(set(ids)) != len(ids) or (inp.target == "bullet" and len(ids) != 1):
        raise _err("fact_entry_count", f"Choose at most {mx} experience(s), without repeats.",
                   field="entry_ids", details={"max": mx})  # fmt: skip
    known = {e.id for e in model.experience}
    for eid in ids:
        if eid not in known:
            raise _err("entry_not_found", "Experience entry not found.", 404, "entry_ids",
                       {"entry_id": eid[:64]})  # fmt: skip


def _target(inp: UserFactIn, allowed: Sequence[str], base: ResumeDraft, hard: bool) -> None:
    if inp.target in allowed:
        return
    if inp.target == "skills" and hard and not any(i.role == "skill" for i in base.items):
        raise _err("fact_no_skills_section", "Your resume has no skills section.",
                   field="target", details={"allowed": allowed})  # fmt: skip
    raise _err("fact_target_not_allowed", "This skill can only be added as a bullet.",
               field="target", details={"allowed": allowed})  # fmt: skip


def validate_fact(
    inp: UserFactIn,
    base: ResumeDraft,
    model: ResumeModel,
    job: JobAnalysis,
    existing: Sequence[UserFact],
    now: str,
    limit: int = DEFAULT_MAX_FACTS,
) -> UserFact:
    """Validate against the draft generated WITHOUT user facts. Raises AppError (never 500)."""
    if not inp.attested:
        raise _err("fact_not_attested", "Confirm that this is true.", field="attested")
    if any(f.canonical == inp.canonical for f in existing):
        raise _err("fact_duplicate", "You already confirmed this skill.", 409, "canonical")
    allowed = allowed_targets(inp.canonical, job, base, model, [f.canonical for f in existing])
    skill = job_skill(job, inp.canonical)
    if not allowed or skill is None:
        raise _err("fact_unknown_skill", "This keyword cannot be confirmed for this job.",
                   field="canonical")  # fmt: skip
    _target(inp, allowed, base, skill.category == "hard")
    _entries(inp, model)
    st = (inp.statement or "").strip()
    if (inp.target == "bullet" and not st) or (
        inp.target == "skills" and inp.statement is not None
    ):
        raise _err("validation_error", "A bullet needs a statement; a skills fact takes none.",
                   field="statement")  # fmt: skip
    if inp.target == "bullet":
        _check_statement(st, skill, job, model)
        _check_redundant_bullet(st, inp.entry_ids[0], base, existing)
    if len(existing) >= limit:
        raise _err("fact_limit", f"You reached the limit of {limit} facts for this draft.",
                   details={"current": limit, "hard_max": HARD_MAX_FACTS})  # fmt: skip
    n = 1 + max((int(f.id[1:]) for f in existing), default=0)
    return UserFact(
        **inp.model_dump(include=set(UserFactIn.model_fields) - {"statement", "expected_revision"}),
        statement=st or None,
        id=f"u{n}", created_at=now, has_number=bool(re.search(r"\d", st)), display=skill.display,
        entry_fps=[fp for e in inp.entry_ids if (fp := entry_fingerprint(model, e))],
    )  # fmt: skip
