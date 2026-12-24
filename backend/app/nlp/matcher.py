"""Token-trie matcher used for skill detection (exact, split and stem matches)."""

import re
from collections.abc import Iterable
from typing import Any, NamedTuple

from app.nlp.stem import light_stem
from app.nlp.stem import stem as snowball_stem
from app.nlp.tokenize import Token, tokenize

_SPLIT_RE = re.compile(r"[-/]")
_END = "\0"
_BREAK_RE = re.compile(r"[.!?;:,|\u2022]")


class Match(NamedTuple):
    canonical: str
    start: int
    end: int
    match_type: str  # "exact" | "stem"


def _split_tokens(tokens: list[Token]) -> list[Token]:
    """Expand tokens containing '-' or '/' into their parts (offsets preserved)."""
    out: list[Token] = []
    for t in tokens:
        if not _SPLIT_RE.search(t.text) or t.text.startswith("."):
            out.append(t)
            continue
        pos = t.start
        for part in _SPLIT_RE.split(t.text):
            if part:
                out.append(Token(part, part.lower(), pos, pos + len(part)))
            pos += len(part) + 1
    return out


def _insert(trie: dict[str, Any], key: tuple[str, ...], canonical: str) -> None:
    node = trie
    for k in key:
        node = node.setdefault(k, {})
    node.setdefault(_END, canonical)


def _walk(trie: dict[str, Any], keys: list[str], i: int) -> tuple[int, str] | None:
    """Longest match starting at keys[i]; returns (token_count, canonical)."""
    node = trie
    best: tuple[int, str] | None = None
    j = i
    while j < len(keys) and keys[j] in node:
        node = node[keys[j]]
        j += 1
        if _END in node:
            best = (j - i, node[_END])
    return best


def _has_long(tokens: Iterable[str]) -> bool:
    return any(len(t) >= 4 for t in tokens)


_GO_VERB_PREV = {"to", "will", "can", "would", "should", "could", "must", "let's", "may"}


def _is_verb_go(text: str, m: Match) -> bool:
    """'Go' as a verb ("going to Go big") is not the language."""
    if m.canonical != "go":
        return False
    prev = re.findall(r"[A-Za-z']+", text[max(0, m.start - 12) : m.start])
    return bool(prev) and prev[-1].lower() in _GO_VERB_PREV


class Matcher:
    def __init__(
        self,
        entries: Iterable[tuple[str, list[str], list[str]]],
        *,
        stem_min_len: int = 4,
        derivational: bool = False,
        exact_only: Iterable[str] = (),
    ) -> None:
        """entries: (canonical, case-insensitive aliases, case-sensitive aliases).

        Stem matching is inflection-only (light_stem) unless `derivational` (used for generic
        "other" keywords). Canonicals in `exact_only` never stem-match.
        """
        stem = snowball_stem if derivational else light_stem
        self._stem_fn = stem
        no_stem = set(exact_only)
        self._exact: dict[str, Any] = {}
        self._exact_split: dict[str, Any] = {}
        self._stem: dict[str, Any] = {}
        self._stem_split: dict[str, Any] = {}
        self._cs: dict[str, Any] = {}
        self._cs_split: dict[str, Any] = {}
        for canonical, aliases, cs_aliases in entries:
            for alias in aliases:
                toks = tokenize(alias)
                if not toks:
                    continue
                keys = tuple(t.lower for t in toks)
                _insert(self._exact, keys, canonical)
                split = tuple(t.lower for t in _split_tokens(toks))
                if split != keys:
                    _insert(self._exact_split, split, canonical)
                if canonical not in no_stem and (
                    stem_min_len == 0 or any(len(k) >= stem_min_len for k in split)
                ):
                    _insert(self._stem, tuple(stem(k) for k in keys), canonical)
                    if split != keys:
                        _insert(self._stem_split, tuple(stem(k) for k in split), canonical)
            for alias in cs_aliases:
                toks = tokenize(alias)
                if not toks:
                    continue
                _insert(self._cs, tuple(t.text for t in toks), canonical)
                split = tuple(t.text for t in _split_tokens(toks))
                if split != tuple(t.text for t in toks):
                    _insert(self._cs_split, split, canonical)

    def find(self, text: str) -> list[Match]:
        whole = tokenize(text)
        parts = _split_tokens(whole)
        cands: list[Match] = []
        streams = (
            (whole, (self._exact, self._cs, self._stem)),
            (parts, (self._exact_split, self._cs_split, self._stem_split)),
        )
        for stream, (t_exact, t_cs, t_stem) in streams:
            lower = [t.lower for t in stream]
            raw = [t.text for t in stream]
            stems = [self._stem_fn(k) for k in lower]
            for i in range(len(stream)):
                for trie, keys, mtype in (
                    (t_exact, lower, "exact"),
                    (t_cs, raw, "exact"),
                    (t_stem, stems, "stem"),
                ):
                    if not trie:
                        continue
                    hit = _walk(trie, keys, i)
                    if hit:
                        n, canon = hit
                        if n > 1 and _BREAK_RE.search(
                            text[stream[i].end : stream[i + n - 1].start]
                        ):
                            continue  # phrase must not span a sentence or list break
                        cands.append(Match(canon, stream[i].start, stream[i + n - 1].end, mtype))
        cands.sort(key=lambda m: (-(m.end - m.start), m.match_type != "exact", m.start))
        chosen: list[Match] = []
        for m in cands:
            if all(m.end <= c.start or m.start >= c.end for c in chosen):
                chosen.append(m)
        chosen.sort(key=lambda m: m.start)
        return [m for m in chosen if not _is_verb_go(text, m)]
