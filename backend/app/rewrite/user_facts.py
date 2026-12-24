"""User-confirmed facts (plan 16c2): structural validation and conversion to draft items."""

import re
import unicodedata
from collections.abc import Sequence

from app.checks.dates import find_dates
from app.errors import AppError
from app.nlp.stem import stem
from app.nlp.taxonomy import load_taxonomy
from app.rewrite.check_facts import _alias_stems
from app.rewrite.facts import extract_facts
from app.rewrite.language import is_english
from app.rewrite.normalize import hidden_chars, words
from app.schemas import ResumeDraft, ResumeModel, UserFact, UserFactIn

DEFAULT_MAX_FACTS = 10
HARD_MAX_FACTS = 50  # absolute cap, not user-changeable
MAX_FACTS = DEFAULT_MAX_FACTS  # backwards-compatible alias
MIN_LEN, MAX_LEN = 20, 240
MAX_COMMAS = 12
_CONTACT = re.compile(
    r"https?://|www\.|[\w.+-]+@[\w-]+\.[\w.-]+|(?<!\d)(?:\+?\d[\d\s().-]{7,}\d)", re.IGNORECASE
)
_SENTENCES = re.compile(r"[.!?]\s+\S")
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


def _check_statement(st: str, canonical: str, model: ResumeModel) -> None:
    tax = load_taxonomy()
    exact = {m.canonical for m in tax.matcher.find(st) if m.match_type == "exact"}
    if canonical not in exact:
        raise _err("fact_without_keyword", "Mention the skill in the sentence.", field="statement")
    f = extract_facts(st)
    if find_dates(st) or f.degrees or _CONTACT.search(st):
        raise _err("fact_not_allowed", _NOT_ALLOWED, field="statement")
    extra = sorted(c for c in f.skills if c != canonical and c not in model.facts.skills)
    if extra:
        raise _err("fact_extra_skill", "Add one fact per skill.", field="statement",
                   details={"skills": extra})  # fmt: skip
    known = {w.lower() for p in model.facts.proper_nouns for w in p.split()}
    own = _alias_stems({canonical})
    ws = words(st)
    for i, w in enumerate(ws):
        lw = w.lower()
        if i == 0 or not w[0].isupper() or lw in known or lw in tax.stopwords:
            continue
        if stem(lw) in own or stem(lw) in model.facts.tokens:
            continue
        raise _err("fact_new_entity", "Names must come from your resume.", field="statement",
                   details={"token": w})  # fmt: skip
    _format(st)
    if is_english(st).non_latin_ratio > 0.2:
        raise _err("fact_language", "Write the fact in English.", field="statement")


def validate_fact(
    inp: UserFactIn,
    base: ResumeDraft,
    model: ResumeModel,
    existing: Sequence[UserFact],
    now: str,
    limit: int = DEFAULT_MAX_FACTS,
) -> UserFact:
    """Validate against the draft generated WITHOUT user facts. Raises AppError (never 500)."""
    if not inp.attested:
        raise _err("fact_not_attested", "Confirm that this is true.", field="attested")
    allowed = {g.canonical for g in base.gaps} | {i.canonical for i in base.implied}
    if inp.canonical not in allowed or inp.canonical not in load_taxonomy().skills:
        if any(f.canonical == inp.canonical for f in existing):
            raise _err("fact_duplicate", "You already confirmed this skill.", 409)
        raise _err(
            "fact_unknown_skill",
            "This keyword is not a skill you can confirm for this job.",
            field="canonical",
        )
    st = (inp.statement or "").strip()
    if inp.target == "bullet":
        if not inp.entry_id or not st:
            raise _err(
                "validation_error", "A bullet needs entry_id and statement.", field="statement"
            )
        if inp.entry_id not in {e.id for e in model.experience}:
            raise _err("entry_not_found", "Experience entry not found.", 404, "entry_id")
        _check_statement(st, inp.canonical, model)
    elif inp.statement is not None or inp.entry_id is not None:
        raise _err(
            "validation_error", "A skills fact takes no entry_id or statement.", field="target"
        )
    key = (inp.canonical, inp.target, inp.entry_id)
    if any((f.canonical, f.target, f.entry_id) == key for f in existing):
        raise _err("fact_duplicate", "You already added this statement.", 409)
    if len(existing) >= limit:
        raise _err("fact_limit", f"You reached the limit of {limit} facts for this draft.",
                   details={"current": limit, "hard_max": HARD_MAX_FACTS})  # fmt: skip
    nums = bool(re.search(r"\d", st))
    n = 1 + max((int(f.id[1:]) for f in existing), default=0)
    return UserFact(
        **inp.model_dump(include=set(UserFactIn.model_fields) - {"statement"}),
        statement=st or None,
        id=f"u{n}", created_at=now, has_number=nums,
    )  # fmt: skip
