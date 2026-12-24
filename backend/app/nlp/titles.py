"""Job title normalisation: reduce a typed title to the core role(s) worth searching for."""

import re

from app.nlp.taxonomy import load_taxonomy
from app.nlp.tokenize import tokenize

LEVEL_WORDS = frozenset(
    {"senior", "sr", "lead", "staff", "principal", "junior", "jr", "mid", "entry", "level", "i"}
    | {"ii", "iii", "iv", "intern"}
)
ROLE_WORDS = {"engineer": "engineer", "developer": "engineer", "programmer": "engineer"}
_SPLIT_RE = re.compile(r"\s*(?:/|\||,|;|\s[-\u2013\u2014]\s|\sand\s|&)\s*", re.I)
_COMPOUNDS = (
    (re.compile(r"\bback[\s-]?end\b", re.I), "backend"),
    (re.compile(r"\bfront[\s-]?end\b", re.I), "frontend"),
    (re.compile(r"\bfull[\s-]?stack\b", re.I), "fullstack"),
)
_NOT_TECH_SUFFIX = ("development", "design", "engineering")


_PAREN_RE = re.compile(r"[(\[{][^)\]}]*[)\]}]")
_SUFFIX_RE = re.compile(r"\s(?:[-\u2013\u2014|@])\s.*$")
_ABBREV = {"sr": "senior", "jr": "junior", "eng": "engineer", "dev": "developer", "mgr": "manager"}
_ABBREV_RE = re.compile(r"\b(" + "|".join(_ABBREV) + r")\b\.?", re.I)


def clean_title(text: str) -> str:
    """Drop (Remote)/(m/f/d) and suffixes after ' - ', ' | ', ' @ '; expand Sr/Jr/Eng/Dev/Mgr."""
    text = _PAREN_RE.sub(" ", text)
    text = _SUFFIX_RE.sub("", text)
    text = _ABBREV_RE.sub(lambda m: _ABBREV[m.group(1).lower()], text)
    return re.sub(r"\s+", " ", text).strip()


def raw_tokens(text: str) -> list[str]:
    """Lowercase tokens with abbreviations and back-end/front-end folded, roles NOT merged."""
    toks = [
        t.lower.strip(".")
        for t in tokenize(
            fold_compounds(_ABBREV_RE.sub(lambda m: _ABBREV[m.group(1).lower()], text))
        )
    ]
    return [t for t in toks if t]


def exact_candidates(title: str) -> list[list[str]]:
    """Token lists that count as the literal title, level words included.

    "Senior / Lead Backend Java Engineer" -> senior backend java engineer, lead backend java
    engineer (and the whole title)."""
    cleaned = clean_title(title)
    parts = [p for p in _SPLIT_RE.split(fold_compounds(cleaned)) if p.strip()]
    out: list[list[str]] = []
    whole = raw_tokens(cleaned)
    if whole:
        out.append(whole)
    levels: list[list[str]] = []
    for part in parts:
        toks = raw_tokens(part)
        if toks and all(t in LEVEL_WORDS for t in toks):
            levels.append(toks)
            continue
        k = 0
        while k < len(toks) and toks[k] in LEVEL_WORDS:
            k += 1
        own, rest = toks[:k], toks[k:]
        for lv in [*levels, own] if own else levels:
            out.append([*lv, *rest])
        if not own and not levels and len(rest) > 1 and any(t in ROLE_WORDS for t in rest):
            out.append(rest)
        levels = []
    return [c for i, c in enumerate(out) if c not in out[:i]]


def fold_compounds(text: str) -> str:
    for pat, repl in _COMPOUNDS:
        text = pat.sub(repl, text)
    return text


def norm_tokens(text: str) -> list[str]:
    """Lowercase tokens with back-end/front-end folded and Developer/Programmer -> engineer."""
    toks = raw_tokens(text)
    return [ROLE_WORDS.get(t, t) for t in toks if t]


def _tech_tokens(text: str) -> set[str]:
    """Tokens of `text` that belong to a technology skill (Java, Python, React, AWS...)."""
    tax = load_taxonomy()
    out: set[str] = set()
    for m in tax.matcher.find(text):
        e = tax.skills[m.canonical]
        if e.category == "hard" and e.group in ("programming", "cloud"):
            if not e.canonical.endswith(_NOT_TECH_SUFFIX):
                out.update(t.lower.strip(".") for t in tokenize(text[m.start : m.end]))
    return out


def title_cores(title: str) -> list[list[str]]:
    """Core role token lists of a title: ["backend", "engineer"] for
    "Senior / Lead Backend Java Engineer". Several lists when the title lists alternatives."""
    folded = fold_compounds(clean_title(title))
    parts = [p for p in _SPLIT_RE.split(folded) if p.strip()]
    cores: list[list[str]] = []
    roles: list[str] = []
    for part in parts:
        toks = norm_tokens(part)
        toks = [t for t in toks if t not in LEVEL_WORDS]
        tech = _tech_tokens(part)
        domain = [t for t in toks if t not in tech and t not in ROLE_WORDS.values()]
        if domain:  # a domain word remains: technology qualifiers can go
            toks = [t for t in toks if t not in tech]
        if not toks:
            continue
        roles.extend(t for t in toks if t in ROLE_WORDS.values())
        cores.append(toks)
    fixed: list[list[str]] = []
    for toks in cores:
        if not any(t in ROLE_WORDS.values() for t in toks) and roles:
            toks = [*toks, roles[-1]]
        if toks not in fixed:
            fixed.append(toks)
    return fixed
