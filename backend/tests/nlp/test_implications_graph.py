"""Loader validation and chain rules (plan 16b3); each load rule has a minimal bad file."""

import json
from pathlib import Path
from typing import Any

import pytest

from app.nlp import implications as imp
from app.nlp.implications import ImplicationDataError, load_implications

FP = [["programming", "data"]]


def rel(
    a: str, b: str, kind: str = "implies", tier: str | None = "strong", why: str = "x" * 20
) -> dict[str, Any]:
    r: dict[str, Any] = {"from": a, "to": b, "kind": kind}
    if tier:
        r["tier"] = tier
    if why is not None:
        r["why"] = why
    return r


def write(tmp_path: Path, rels: list[dict[str, Any]], fp: list[list[str]] = FP) -> Path:
    p = tmp_path / "i.json"
    p.write_text(json.dumps({"version": "t", "family_pairs": fp, "relations": rels}))
    return p


def test_valid_minimal(tmp_path: Path) -> None:
    g = load_implications(write(tmp_path, [rel("spring boot", "spring"), rel("spring", "java")]))
    assert g.version == "t" and len(g.relations) == 2


def bad(tmp_path: Path, rels: list[dict[str, Any]], fp: list[list[str]] = FP) -> None:
    with pytest.raises(ImplicationDataError):
        load_implications(write(tmp_path, rels, fp))


def test_unknown_id(tmp_path: Path) -> None:
    bad(tmp_path, [rel("spring boot", "nonexistent")])


def test_soft_skill_rejected(tmp_path: Path) -> None:
    bad(tmp_path, [rel("spring boot", "leadership")])


def test_duplicate_pair(tmp_path: Path) -> None:
    bad(tmp_path, [rel("spring boot", "spring"), rel("spring boot", "spring")])


def test_two_kinds(tmp_path: Path) -> None:
    bad(tmp_path, [rel("spring boot", "spring"), rel("spring boot", "spring", "related", None)])


def test_self_relation(tmp_path: Path) -> None:
    bad(tmp_path, [rel("java", "java")])


def test_inverse(tmp_path: Path) -> None:
    bad(tmp_path, [rel("spring", "java"), rel("java", "spring")])


def test_cycle(tmp_path: Path) -> None:
    bad(tmp_path, [rel("spring boot", "spring"), rel("spring", "java"), rel("java", "spring boot")])


def test_missing_tier(tmp_path: Path) -> None:
    bad(tmp_path, [rel("spring", "java", tier=None)])


def test_bad_tier(tmp_path: Path) -> None:
    bad(tmp_path, [rel("spring", "java", tier="maybe")])


def test_missing_why(tmp_path: Path) -> None:
    r = rel("spring", "java")
    del r["why"]
    bad(tmp_path, [r])


def test_short_why(tmp_path: Path) -> None:
    bad(tmp_path, [rel("spring", "java", why="short")])


def test_group_pair_not_allowed(tmp_path: Path) -> None:
    bad(tmp_path, [rel("spring", "accounting")])
    bad(tmp_path, [rel("pandas", "python")], fp=[])


@pytest.mark.parametrize("content", ["", "not json", "[]", '{"version": "1"}'])
def test_unreadable(tmp_path: Path, content: str) -> None:
    p = tmp_path / "i.json"
    p.write_text(content)
    with pytest.raises(ImplicationDataError):
        load_implications(p)


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ImplicationDataError):
        load_implications(tmp_path / "nope.json")


def test_fail_closed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(imp, "IMPLICATIONS_PATH", tmp_path / "nope.json")
    imp.get_implications.cache_clear()
    try:
        assert imp.get_implications() is None
    finally:
        imp.get_implications.cache_clear()


def graph(tmp_path: Path, rels: list[dict[str, Any]]) -> imp.ImplicationGraph:
    return load_implications(write(tmp_path, rels))


def test_hop_rules(tmp_path: Path) -> None:
    g = graph(
        tmp_path,
        [
            rel("spring boot", "spring"),
            rel("spring", "java"),
            rel("jpa", "java", tier="likely"),
            rel("hibernate", "jpa", tier="likely"),
            rel("junit", "java"),
        ],
    )
    assert [h.target for h in g.chains_to("java", {"spring boot"})[0]] == ["spring", "java"]
    assert g.chains_to("spring boot", {"java"}) == []
    assert g.chains_to("java", {"hibernate"}) == []  # likely never chains
    assert g.chains_to("java", {"jpa"}) == []  # likely off by default
    assert len(g.chains_to("java", {"jpa"}, allow_likely=True)[0]) == 1


def test_three_hops_rejected(tmp_path: Path) -> None:
    g = graph(
        tmp_path, [rel("react", "javascript"), rel("next.js", "react"), rel("nuxt.js", "next.js")]
    )
    assert g.chains_to("javascript", {"nuxt.js"}) == []
    assert len(g.chains_to("javascript", {"next.js"})[0]) == 2


def test_related_is_not_evidence(tmp_path: Path) -> None:
    g = graph(tmp_path, [rel("kubernetes", "docker", "related", None)])
    assert g.chains_to("docker", {"kubernetes"}, allow_likely=True) == []
    assert g.related_to("docker") == ["kubernetes"]
