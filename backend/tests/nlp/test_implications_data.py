"""Tests over the shipped implications.json (plan 16b4)."""

import json
from pathlib import Path

import pytest

from app.nlp.implications import IMPLICATIONS_PATH, ImplicationGraph, load_implications
from app.nlp.taxonomy import load_taxonomy

SNAPSHOT = Path(__file__).parent / "implications_closure.json"
NEGATIVE = [
    ("java", "spring boot"),
    ("sql", "postgresql"),
    ("kubernetes", "docker"),
    ("git", "github"),
    ("javascript", "react"),
    ("aws", "ec2"),
    ("python", "django"),
    ("ci/cd", "jenkins"),
    ("machine learning", "pytorch"),
    ("serverless", "lambda"),
    ("javascript", "typescript"),
    ("javascript", "node.js"),
    ("unit testing", "junit"),
    ("test automation", "selenium"),
    ("docker", "kubernetes"),
    ("react", "css"),
    ("react", "html"),
    ("spark", "python"),
    ("machine learning", "python"),
    ("terraform", "aws"),
]
POSITIVE = [
    ("spring boot", "java", 2),
    ("postgresql", "sql", 1),
    ("next.js", "javascript", 2),
    ("github actions", "ci/cd", 1),
    ("terraform", "infrastructure as code", 1),
]


@pytest.fixture(scope="module")
def graph() -> ImplicationGraph:
    return load_implications()


def _raw() -> dict:  # type: ignore[type-arg]
    return json.loads(IMPLICATIONS_PATH.read_text(encoding="utf-8"))


def test_ids_exist_and_hard(graph: ImplicationGraph) -> None:
    skills = load_taxonomy().skills
    for r in graph.relations:
        assert skills[r.source].category == "hard" and skills[r.target].category == "hard"


def test_unique_pairs_no_self_no_two_kinds(graph: ImplicationGraph) -> None:
    pairs = [(r.source, r.target) for r in graph.relations]
    assert len(pairs) == len(set(pairs))
    assert all(a != b for a, b in pairs)
    unordered = [frozenset(p) for p in pairs]
    assert len(unordered) == len(set(unordered))


def test_no_cycles_or_inverse(graph: ImplicationGraph) -> None:
    imp = {(r.source, r.target) for r in graph.relations if r.kind == "implies"}
    assert not any((b, a) in imp for a, b in imp)
    # a 2-hop closure never returns to its origin
    for src, paths in graph.closure().items():
        assert all(p[-1] != src for p in paths)


def test_tier_and_why(graph: ImplicationGraph) -> None:
    for r in graph.relations:
        assert r.why.strip()
        if r.kind == "implies":
            assert r.tier in ("strong", "likely") and len(r.why) >= 15
        else:
            assert r.tier is None


def test_family_pairs_allowed(graph: ImplicationGraph) -> None:
    skills = load_taxonomy().skills
    raw = _raw()
    allowed = {frozenset(p) for p in raw["family_pairs"]}
    core = {"programming", "data", "cloud", "devops", "quality"}
    assert all(set(p) <= core for p in raw["family_pairs"])
    for r in graph.relations:
        ga, gb = skills[r.source].group, skills[r.target].group
        assert ga == gb or frozenset((ga, gb)) in allowed


@pytest.mark.parametrize(("a", "b"), NEGATIVE)
def test_negative_list(graph: ImplicationGraph, a: str, b: str) -> None:
    for allow in (False, True):
        assert graph.chains_to(b, {a}, allow_likely=allow) == []


@pytest.mark.parametrize(("a", "b", "hops"), POSITIVE)
def test_positive_list(graph: ImplicationGraph, a: str, b: str, hops: int) -> None:
    chains = graph.chains_to(b, {a})
    assert chains and len(chains[0]) == hops
    assert all(h.tier == "strong" for h in chains[0])


def test_no_aliases_shared(graph: ImplicationGraph) -> None:
    skills = load_taxonomy().skills
    for r in graph.relations:
        assert not set(skills[r.source].aliases) & set(skills[r.target].aliases)


def test_seed_sizes(graph: ImplicationGraph) -> None:
    imp = [r for r in graph.relations if r.kind == "implies"]
    rel = [r for r in graph.relations if r.kind == "related"]
    assert 90 <= len(imp) <= 130
    assert 10 <= len(rel) <= 20


def test_closure_snapshot(graph: ImplicationGraph) -> None:
    data = {k: [list(p) for p in v] for k, v in graph.closure().items()}
    if not SNAPSHOT.exists():  # first run creates it; review the diff afterwards
        SNAPSHOT.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
    assert data == json.loads(SNAPSHOT.read_text()), "closure changed: review and update snapshot"


def test_version_and_taxonomy(graph: ImplicationGraph) -> None:
    assert graph.version == _raw()["version"]
    assert load_taxonomy().version != "2026.01"
