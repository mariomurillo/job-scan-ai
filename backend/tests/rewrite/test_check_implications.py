"""Verification table for implications (plan 16b2): valid forms accepted, abuses rejected."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import pytest  # noqa: E402
from draft_helpers import (  # noqa: E402
    faithful,
    hop,
    item,
    job,
    make_model,
    skill_imply,
    span,
    to_imply,
)

from app.rewrite.checker import verify_draft  # noqa: E402

M = make_model()
BUL = "Built services with Spring Boot and PostgreSQL that cut latency by 35% for 2M users."


def codes(d, jb=None, **kw) -> set[str]:  # type: ignore[no-untyped-def]
    return {v.code for v in verify_draft(d, M, jb or job("java"), **kw)}


def inline(text: str, **kw):  # type: ignore[no-untyped-def]
    d = faithful(M)
    it = to_imply(item(d, M, "Built services"), text, "inline_paren", **kw)
    return d, it


def test_valid_inline_paren() -> None:
    d, _ = inline(BUL.replace("Spring Boot", "Spring Boot (Java)"))
    assert codes(d) == set()


def test_valid_skills_item() -> None:
    d = faithful(M)
    skill_imply(d, M)
    assert codes(d) == set()


def test_valid_summary_paren() -> None:
    d = faithful(M)
    sk = [s.id for s in M.spans.values() if s.text == "Spring Boot" and s.kind == "skill_item"][0]
    it = item(d, M, "Backend engineer with")
    it.sources, it.op, it.role = [sk], "imply", "summary"
    to_imply(it, "Experienced with Spring Boot (Java).", "summary_paren", [sk])
    assert codes(d) == set()


@pytest.mark.parametrize(
    "text",
    [
        BUL.replace("Spring Boot", "Spring Boot (Java 17)"),
        BUL.replace("Spring Boot", "Spring Boot (5 years of Java)"),
        BUL.replace("Spring Boot", "Spring Boot (expert Java)"),
        BUL.replace("Spring Boot", "Java and Spring Boot"),
        BUL.replace("Spring Boot", "Spring Boot (Java) (Java)"),
        BUL.replace("Spring Boot and", "Spring Boot (Java) and Spring (Java)"),
        BUL + " Developed in Java.",
    ],
)
def test_wording_abuse(text: str) -> None:
    d, _ = inline(text)
    assert codes(d) & {"implication_wording", "new_number", "new_term", "new_skill"}


def test_wrong_direction_and_missing_relation() -> None:
    d, _ = inline(BUL.replace("Spring Boot", "Spring Boot (Java)"), chain=[hop("java", "spring")])
    assert "implication_wrong_direction" in codes(d)
    d, _ = inline(BUL, chain=[hop("kubernetes", "docker")], target="docker", anchor="kubernetes")
    assert "implication_missing" in codes(d, job("docker"))  # `related` is never evidence


def test_three_hops_and_weak_chain() -> None:
    long = [
        hop("spring boot", "spring"),
        hop("spring", "java"),
        hop("java", "object-oriented programming"),
    ]
    d, _ = inline(BUL.replace("Spring Boot", "Spring Boot (Java)"), chain=long)
    assert "implication_too_long" in codes(d)
    d, _ = inline(
        BUL.replace("Spring Boot", "Spring Boot (Java)"), chain=[hop("spring boot", "java")]
    )
    assert "implication_missing" in codes(d)
    d, _ = inline(BUL, chain=[hop("spring", "java"), hop("spring boot", "spring")])
    assert "implication_weak_chain" in codes(d)


def test_unanchored() -> None:
    t = BUL.replace("Spring Boot", "Spring Boot (Java)")
    d, _ = inline(t, spans=[])
    assert "implication_unanchored" in codes(d)
    d, _ = inline(t, anchor="spring")
    assert {"implication_unanchored", "implication_missing"} & codes(d)
    d, _ = inline(t, spans=[span(M, "Docker and")])
    assert "implication_unanchored" in codes(d)


def test_not_needed_and_version() -> None:
    d, it = inline(BUL.replace("Spring Boot", "Spring Boot (Java)"))
    assert "implication_not_needed" in codes(d, job("docker"))
    it.implication.data_version = "1999.01"  # type: ignore[union-attr]
    assert "implication_version_mismatch" in codes(d)
    d = faithful(M)
    skill_imply(
        d,
        M,
        "Python",
        chain=[hop("spring boot", "spring"), hop("spring", "python")],
        target="python",
    )
    assert {"implication_wrong_direction", "implication_missing"} & codes(d, job("python"))


@pytest.mark.parametrize("role", ["headline", "entry_title", "entry_company", "education", "cert"])
def test_implied_term_forbidden_roles(role: str) -> None:
    d = faithful(M)
    sk = [s.id for s in M.spans.values() if s.text == "Spring Boot" and s.kind == "skill_item"][0]
    it = item(d, M, "Backend engineer with")
    it.role, it.sources = role, [sk]  # type: ignore[assignment]
    to_imply(it, "Spring Boot (Java)", "inline_paren", [sk])
    assert "implication_wording" in codes(d)


def test_skill_item_must_be_exact_display() -> None:
    d = faithful(M)
    skill_imply(d, M, "Java 17")
    assert codes(d) & {"implication_wording", "new_number"}
    d = faithful(M)
    skill_imply(d, M, "Java, Python")
    assert "implication_wording" in codes(d)
