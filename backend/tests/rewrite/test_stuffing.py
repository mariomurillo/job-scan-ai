"""Stuffing guard: caps per term, keyword blocks, duplicate skills."""
# ruff: noqa: E501

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from draft_helpers import faithful, item, job, make_model, skill_imply  # noqa: E402

from app.rewrite.checker import verify_draft  # noqa: E402
from app.schemas import DraftItem  # noqa: E402

M = make_model()


def codes(d) -> set[str]:  # type: ignore[no-untyped-def]
    return {v.code for v in verify_draft(d, M, job("java"))}


def test_term_repeated_in_one_bullet() -> None:
    d = faithful(M)
    it = item(d, M, "Wrote automated")
    it.op, it.text = "rephrase", "Wrote automated tests with pytest and pytest."
    assert "keyword_overuse" in codes(d)


def test_term_repeated_across_draft_over_cap() -> None:
    d = faithful(M)
    for n in range(4):
        d.items.append(
            DraftItem(
                id=f"x{n}", section="summary", role="summary", text="Experienced with Docker.",
                sources=[next(s.id for s in M.spans.values() if s.text == "Docker" and s.kind == "skill_item")],
                op="compose_summary", decision="pending",
            )
        )  # fmt: skip
    assert "keyword_overuse" in codes(d)


def test_keyword_block() -> None:
    d = faithful(M)
    it = item(d, M, "Wrote automated")
    it.op, it.text = (
        "rephrase",
        "Wrote automated tests with pytest, " + ", ".join(f"x{n}" for n in range(14)),
    )
    assert "keyword_block" in codes(d)


def test_duplicate_skill() -> None:
    d = faithful(M)
    d.items.append(next(i for i in d.items if i.text == "Python").model_copy(update={"id": "dup"}))
    assert "duplicate_skill" in codes(d)


def test_implied_term_at_most_twice() -> None:
    d = faithful(M)
    skill_imply(d, M)
    for n in range(2):
        d.items.append(
            DraftItem(
                id=f"y{n}", section="summary", role="summary", text="Experienced with Spring Boot (Java).",
                sources=d.items[-1].sources, op="imply", decision="pending",
                implication=d.items[-1].implication,
            )
        )  # fmt: skip
    assert "keyword_overuse" in codes(d)
