"""Curated skill implications (plan 16b3): data-driven, versioned, fails closed.

Nothing is inferred by code, by `group` or by an LLM: only relations written in
`data/implications.json` count. `related` relations are never evidence.
"""

import json
import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.nlp.taxonomy import load_taxonomy
from app.schemas.rewrite import Implication, ImplicationHop

MAX_HOPS = 2
IMPLICATIONS_PATH = Path(__file__).parent / "data" / "implications.json"
logger = logging.getLogger("resumatch.implications")
_WHY_MIN = 15


class ImplicationDataError(ValueError):
    """implications.json is invalid; the generator must fall back to strict mode."""


def _check_relation(r: Implication, skills: dict[str, Any], pairs: set[frozenset[str]]) -> None:
    for sid in (r.source, r.target):
        entry = skills.get(sid)
        if entry is None:
            raise ImplicationDataError(f"unknown skill id: {sid!r}")
        if entry.category != "hard":
            raise ImplicationDataError(f"not a hard skill: {sid!r}")
    if r.source == r.target:
        raise ImplicationDataError(f"self relation: {r.source!r}")
    if not r.why.strip():
        raise ImplicationDataError(f"missing why: {r.source!r}->{r.target!r}")
    if r.kind == "implies":
        if r.tier is None:
            raise ImplicationDataError(f"missing tier: {r.source!r}->{r.target!r}")
        if len(r.why.strip()) < _WHY_MIN:
            raise ImplicationDataError(f"why too short: {r.source!r}->{r.target!r}")
    ga, gb = skills[r.source].group, skills[r.target].group
    if ga != gb and frozenset((ga, gb)) not in pairs:
        raise ImplicationDataError(f"group pair not allowed: {r.source!r}({ga}) {r.target!r}({gb})")


def _has_cycle(adj: dict[str, list[str]]) -> bool:
    state: dict[str, int] = {}

    def visit(n: str) -> bool:
        state[n] = 1
        for m in adj.get(n, ()):
            if state.get(m) == 1 or (m not in state and visit(m)):
                return True
        state[n] = 2
        return False

    return any(n not in state and visit(n) for n in list(adj))


@dataclass(frozen=True)
class ImplicationGraph:
    version: str
    relations: tuple[Implication, ...]

    def _implies(self) -> dict[str, list[Implication]]:
        out: dict[str, list[Implication]] = {}
        for r in self.relations:
            if r.kind == "implies":
                out.setdefault(r.source, []).append(r)
        return out

    def related_to(self, canonical: str) -> list[str]:
        """Skills `related` to `canonical` (either direction); never evidence."""
        out = {r.target for r in self.relations if r.kind == "related" and r.source == canonical}
        out |= {r.source for r in self.relations if r.kind == "related" and r.target == canonical}
        return sorted(out)

    def chains_to(
        self, target: str, have: set[str], *, allow_likely: bool = False
    ) -> list[list[ImplicationHop]]:
        """Valid chains (<= MAX_HOPS) from a skill in `have` to `target`.

        One hop may be `strong` (or `likely` when allowed); two hops need both `strong`.
        Sorted: fewer hops, more strong hops, then source/path alphabetically.
        """
        adj = self._implies()
        chains: list[list[ImplicationHop]] = []
        for first_src, firsts in adj.items():
            if first_src not in have:
                continue
            for r1 in firsts:
                if r1.tier == "likely" and not allow_likely:
                    continue
                h1 = _hop(r1)
                if r1.target == target:
                    chains.append([h1])
                elif r1.tier == "strong" and MAX_HOPS >= 2:
                    for r2 in adj.get(r1.target, ()):
                        if r2.target == target and r2.tier == "strong" and r2.target != first_src:
                            chains.append([h1, _hop(r2)])
        chains.sort(key=lambda c: (len(c), -sum(h.tier == "strong" for h in c), _key(c)))
        return chains

    def closure(self) -> dict[str, list[tuple[str, ...]]]:
        """Every valid chain per source skill (both tiers allowed for 1 hop), for review."""
        adj = self._implies()
        out: dict[str, list[tuple[str, ...]]] = {}
        for src in sorted(adj):
            paths: list[tuple[str, ...]] = []
            for r1 in adj[src]:
                paths.append((src, r1.target))
                if r1.tier == "strong":
                    paths += [
                        (src, r1.target, r2.target)
                        for r2 in adj.get(r1.target, ())
                        if r2.tier == "strong"
                    ]
            out[src] = sorted(paths)
        return out


def _hop(r: Implication) -> ImplicationHop:
    assert r.tier is not None
    return ImplicationHop(source=r.source, target=r.target, tier=r.tier, why=r.why)


def _key(c: list[ImplicationHop]) -> tuple[str, ...]:
    return tuple(x for h in c for x in (h.source, h.target))


def load_implications(path: Path | None = None) -> ImplicationGraph:
    """Read and validate the file; raises ImplicationDataError when anything is wrong."""
    p = path or IMPLICATIONS_PATH
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        version = str(raw["version"])
        pairs = {frozenset(x) for x in raw["family_pairs"]}
        rels = [
            Implication(
                source=x["from"],
                target=x["to"],
                kind=x["kind"],
                tier=x.get("tier"),
                why=x.get("why", ""),
            )
            for x in raw["relations"]
        ]
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise ImplicationDataError(f"cannot read implications: {e}") from e
    skills = load_taxonomy().skills
    seen: set[tuple[str, str]] = set()
    adj: dict[str, list[str]] = {}
    for r in rels:
        if r.kind == "implies" and r.tier not in ("strong", "likely"):
            raise ImplicationDataError(f"invalid tier: {r.source!r}->{r.target!r}")
        _check_relation(r, skills, pairs)
        if (r.source, r.target) in seen:
            raise ImplicationDataError(f"duplicate pair: {r.source!r}->{r.target!r}")
        seen.add((r.source, r.target))
        if r.kind == "implies":
            adj.setdefault(r.source, []).append(r.target)
    kinds: dict[frozenset[str], set[str]] = {}
    for r in rels:
        kinds.setdefault(frozenset((r.source, r.target)), set()).add(r.kind)
    for pair, ks in kinds.items():
        if len(ks) > 1:
            raise ImplicationDataError(f"pair with two kinds: {sorted(pair)}")
    for r in rels:
        if r.kind == "implies" and r.source in adj.get(r.target, ()):
            raise ImplicationDataError(f"inverse implies: {r.source!r}<->{r.target!r}")
    if _has_cycle(adj):
        raise ImplicationDataError("cycle in implies")
    _check_aliases(rels, skills)
    return ImplicationGraph(version=version, relations=tuple(rels))


def _check_aliases(rels: list[Implication], skills: dict[str, Any]) -> None:
    for r in rels:
        a, b = skills[r.source], skills[r.target]
        if set(a.aliases) & set(b.aliases):
            raise ImplicationDataError(f"aliases of one canonical: {r.source!r}, {r.target!r}")


@lru_cache(maxsize=1)
def get_implications() -> ImplicationGraph | None:
    """The shipped graph, or None (strict mode) when the file is invalid or missing."""
    try:
        return load_implications()
    except ImplicationDataError:
        logger.error("event=implications_disabled operation=initialization outcome=failed")
        return None
