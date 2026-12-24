"""Fact-level grounding checks for one draft item (plan 16b2): numbers, dates, skills, terms."""

import re
from dataclasses import dataclass, field

from app.nlp.stem import stem
from app.nlp.taxonomy import load_taxonomy
from app.rewrite.facts import extract_facts
from app.rewrite.glue import LLM_GLUE_WORDS as GLUE_WORDS
from app.rewrite.normalize import (
    hidden_chars,
    mixed_script_words,
    number_words,
    vocab_stems,
    words,
)
from app.schemas import ResumeModel, SourceFacts
from app.schemas.rewrite import Violation

HEADINGS = (
    "Summary",
    "Experience",
    "Skills",
    "Education",
    "Certifications",
    "Projects",
    "Additional Information",
)
TEMPLATES = (
    "Experienced with {skills}.",
    "Background in {titles}.",
    "Most recently {title} at {company}.",
    "{headline}",
)
ALLOWED_TEMPLATE_STEMS = frozenset(
    s for t in (*TEMPLATES, *HEADINGS) for s in vocab_stems(t.replace("{", " ").replace("}", " "))
)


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


def source_view(model: ResumeModel, span_ids: list[str]) -> SourceView:
    text = "\n".join(model.spans[s].text for s in span_ids if s in model.spans)
    f = extract_facts(text)
    return SourceView(
        text=text,
        facts=f,
        stems=vocab_stems(text),
        words={w.lower() for w in words(text)},
        number_words=number_words(text),
        skills=set(f.skills),
    )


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
) -> list[Violation]:
    """Everything in `text` must come from `src` (plus an allowed implication target)."""
    f = extract_facts(text)
    out: list[Violation] = []

    def add(code: str, tok: str) -> None:
        v = Violation(item_id=item_id, code=code, token=tok, message=f"{code}: {tok}")
        if v not in out:
            out.append(v)

    for n in f.numbers:
        if n not in src.facts.numbers:
            add("new_number", n)
    for w in number_words(text) - src.number_words:
        add("new_number", w)
    src_runs = _digit_runs(src.text)
    for run in sorted(_digit_runs(text) - src_runs):  # safety net: any digit string not in source
        add("changed_date" if re.fullmatch(r"(19|20)\d{2}", run) else "new_number", run)
    for d in f.dates:
        if d not in src.facts.dates:
            add("changed_date", d)
    allowed_skills = src.skills | set(extra_skills)
    for s in f.skills:
        if s not in allowed_skills:
            add("new_skill", s)
    for g in f.degrees:
        if g not in src.facts.degrees:
            add("new_degree", g)
    allowed = set(src.stems) | _alias_stems(
        allowed_skills if allow_alias_swap else set(extra_skills)
    )
    if template_ok:
        allowed |= ALLOWED_TEMPLATE_STEMS
    allowed |= extra_stems
    stop = load_taxonomy().stopwords
    claim_stems = {stem(w) for w in src.words}
    caps = {w for w in words(text) if w[0].isupper()}
    for i, w in enumerate(words(text)):
        lw = w.lower()
        if lw in CLAIM_WORDS or (lw in stop and lw not in GLUE_WORDS):
            # `senior`, `every week`, `remote`... say something: they must be in the source
            if stem(lw) not in claim_stems and lw not in src.words:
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
