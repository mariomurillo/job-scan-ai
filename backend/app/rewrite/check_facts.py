"""Fact-level grounding checks for one draft item (plan 16b2): numbers, dates, skills, terms."""

import re
from dataclasses import dataclass, field

from app.checks.dates import total_years
from app.nlp.stem import stem
from app.nlp.taxonomy import load_taxonomy
from app.rewrite.facts import extract_facts
from app.rewrite.glue import LLM_GLUE_WORDS as GLUE_WORDS
from app.rewrite.hygiene import TYPO_STEM_EQUIVALENTS, typo_grounding_extras
from app.rewrite.normalize import (
    MONTH_WORDS,
    hidden_chars,
    mixed_script_words,
    number_words,
    squash,
    vocab_stems,
    words,
)
from app.schemas import ResumeModel, SourceFacts
from app.schemas.rewrite import Violation

HEADINGS = (
    "Summary",
    "Professional Summary",
    "Experience",
    "Professional Experience",
    "Skills",
    "Technical Skills",
    "Education",
    "Certifications",
    "Certifications, Training & Awards",
    "Projects",
    "Additional Information",
)
TEMPLATES = (
    "Experienced with {skills}.",
    "Core strengths in {skills}.",
    "Background in {titles}.",
    "Most recently {title} at {company}.",
    "Tech Stack: {skills}",
    "{headline}",
)
ALLOWED_TEMPLATE_STEMS = frozenset(
    s for t in (*TEMPLATES, *HEADINGS) for s in vocab_stems(t.replace("{", " ").replace("}", " "))
)
_YEARS_CLAIM_RE = re.compile(r"(?<![\w.,$€£-])([0-9]{1,3})\+?\s+(?:years?|yrs?)\b", re.IGNORECASE)
_TEMPLATE_CORE_PREFIX_RE = re.compile(r"^Core\s+strengths\s+in\s+", re.IGNORECASE)


# JD boilerplate words that are "stopwords" for matching but carry a claim when written in a
# resume (seniority, scale, quality, duration). They need grounding like any other word.
CLAIM_WORDS = frozenset(
    """senior junior leader leading proven strong excellent best high highly global experience
    knowledge year years month months key core successful success great good diverse growing
    growth fast overall primary main full annual daily ideal demonstrated responsible
    responsibility responsibilities ability abilities able several many various most more
    new business businesses industry world people company""".split()
)


@dataclass
class SourceView:
    text: str
    facts: SourceFacts
    stems: set[str]
    words: set[str]
    number_words: set[str]
    skills: set[str] = field(default_factory=set)
    max_years: int | None = None


def source_view_from_text(text: str) -> SourceView:
    f = extract_facts(text)
    return SourceView(
        text=text,
        facts=f,
        stems=vocab_stems(text),
        words={w.lower() for w in words(text)},
        number_words=number_words(text),
        skills=set(f.skills),
    )


def source_view(model: ResumeModel, span_ids: list[str]) -> SourceView:
    text = "\n".join(model.spans[s].text for s in span_ids if s in model.spans)
    return source_view_from_text(text)


def resume_years(model: ResumeModel) -> int | None:
    """Deterministic total years of experience computed strictly from experience date spans."""
    parts = [
        squash(model.spans[e.dates].text)
        for e in model.experience
        if e.dates and e.dates in model.spans
    ]
    return total_years("\n".join(parts)) if parts else None


def summary_grounding_span_ids(model: ResumeModel, text: str) -> list[str]:
    """Use source summaries, role titles, skills, and evidence for the skills cited."""
    summary = sorted(
        (sid for sid in model.summary if sid in model.spans),
        key=lambda sid: (model.spans[sid].start, sid),
    )
    titles = [
        entry.title
        for entry in model.experience
        if entry.title is not None and entry.title in model.spans
    ]
    skills = [sid for sid in model.skills if model.spans[sid].kind == "skill_item"]
    mentioned = extract_facts(text).skills
    evidence = {sid for canon in mentioned for sid in model.facts.skills.get(canon, ())}
    experience = [
        sid
        for entry in model.experience
        for sid in (*entry.bullets, *entry.tech_stack)
        if sid in evidence
    ]
    return list(dict.fromkeys([*summary, *titles, *skills, *experience]))


def summary_source_view(
    model: ResumeModel,
    span_ids: list[str],
    *,
    extra_skills: frozenset[str] = frozenset(),
    max_years: int | None = None,
) -> SourceView:
    """Whole-resume SourceView for synthesized summaries + confirmed skills + capped years."""
    src = source_view(model, span_ids)
    if extra_skills:
        src.skills |= set(extra_skills)
    if max_years is not None and max_years > 0:
        src.max_years = max_years
        src.words |= {"year", "years", "experience"}
        src.stems |= {stem("year"), stem("years"), stem("experience")}
    return src


def _alias_stems(canonicals: set[str]) -> set[str]:
    skills = load_taxonomy().skills
    out: set[str] = set()
    for c in canonicals:
        if c in skills:
            for a in (skills[c].display, *skills[c].aliases):
                out |= vocab_stems(a)
    return out


def _digit_runs(text: str) -> set[str]:
    return set(re.findall(r"\d+", text.replace(",", "")))


def check_hygiene(item_id: str, text: str) -> list[Violation]:
    out = [
        Violation(item_id=item_id, code="hidden_text", token=repr(c))
        for c in hidden_chars(text)[:1]
    ]
    out += [Violation(item_id=item_id, code="homoglyph", token=w) for w in mixed_script_words(text)]
    return out


def check_facts(
    item_id: str,
    text: str,
    src: SourceView,
    *,
    extra_skills: frozenset[str] = frozenset(),
    allow_alias_swap: bool = False,
    template_ok: bool = False,
    extra_stems: frozenset[str] = frozenset(),
    context_text: str = "",
) -> list[Violation]:
    """Everything in `text` must come from `src` (plus an allowed implication target)."""
    out: list[Violation] = []

    def add(code: str, tok: str) -> None:
        v = Violation(item_id=item_id, code=code, token=tok, message=f"{code}: {tok}")
        if v not in out:
            out.append(v)

    numeric_text = text
    max_years = src.max_years
    if max_years is not None:

        def check_years(match: re.Match[str]) -> str:
            if 1 <= int(match[1]) <= max_years:
                return " years"
            add("new_number", match[0])
            return match[0]

        numeric_text = _YEARS_CLAIM_RE.sub(check_years, text)
    f = extract_facts(numeric_text)
    allowed_numbers = set(src.facts.numbers)
    for n in f.numbers:
        if n not in allowed_numbers:
            add("new_number", n)
    for w in number_words(text) - src.number_words:
        add("new_number", w)
    for run in sorted(_digit_runs(numeric_text) - _digit_runs(src.text)):
        add("changed_date" if re.fullmatch(r"(19|20)\d{2}", run) else "new_number", run)
    for d in f.dates:
        if d not in src.facts.dates:
            add("changed_date", d)

    typo_skills, typo_stems, typo_words = typo_grounding_extras(src.text, context_text)
    allowed_skills = src.skills | set(extra_skills) | typo_skills
    for s in f.skills:
        if s not in allowed_skills:
            add("new_skill", s)
    for g in f.degrees:
        if g not in src.facts.degrees:
            add("new_degree", g)
    allowed = (
        set(src.stems)
        | _alias_stems(allowed_skills if allow_alias_swap else set(extra_skills) | typo_skills)
        | typo_stems
    )
    if template_ok:
        allowed |= ALLOWED_TEMPLATE_STEMS
    allowed |= extra_stems
    stop = load_taxonomy().stopwords
    src_words = set(src.words) | typo_words
    claim_stems = {stem(w) for w in src_words}
    caps = {w for w in words(text) if w[0].isupper()}
    dates_match = bool(f.dates) and set(f.dates) <= set(src.facts.dates)
    for i, w in enumerate(words(text)):
        lw = w.lower()
        if dates_match and lw in MONTH_WORDS:
            continue
        if template_ok and i == 0 and lw == "core" and _TEMPLATE_CORE_PREFIX_RE.match(text):
            continue
        if lw in CLAIM_WORDS or (lw in stop and lw not in GLUE_WORDS):
            # `senior`, `every week`, `remote`... say something: they must be in the source
            if stem(lw) not in claim_stems and lw not in src_words:
                add("new_term", w)
            continue
        if lw in stop or lw == "percent" or len(lw) < 2:
            continue
        if stem(lw) in allowed:
            continue
        if not vocab_stems(lw):
            continue  # month words are covered by the date check
        add("new_entity" if w in caps and i > 0 else "new_term", w)
    return out


__all__ = [
    "ALLOWED_TEMPLATE_STEMS",
    "CLAIM_WORDS",
    "HEADINGS",
    "TEMPLATES",
    "TYPO_STEM_EQUIVALENTS",
    "SourceView",
    "check_facts",
    "check_hygiene",
    "resume_years",
    "source_view",
    "source_view_from_text",
    "summary_grounding_span_ids",
    "summary_source_view",
]
