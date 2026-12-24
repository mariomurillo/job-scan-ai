"""Fail-closed behaviour: likely tier, missing data, verifier errors, revert vs discard."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import pytest  # noqa: E402
from draft_helpers import (  # noqa: E402
    RESUME,
    faithful,
    hop,
    item,
    job,
    make_model,
    skill_imply,
    to_imply,
)

from app.nlp.implications import ImplicationDataError, get_implications, load_implications  # noqa: E402
from app.rewrite.checker import verify_draft  # noqa: E402
from app.rewrite.enforce import FAILED, enforce_draft  # noqa: E402
from app.rewrite.render import DraftRejected, render_text  # noqa: E402

M = make_model()
MAVEN = make_model(RESUME.replace("Spring Boot\n", "Maven\n"))
BUL = "Built services with Spring Boot and PostgreSQL that cut latency by 35% for 2M users."


def test_likely_tier_disabled_by_default() -> None:
    d = faithful(MAVEN)
    skill_imply(d, MAVEN, chain=[hop("maven", "java", "likely")], anchor="maven")
    got = {v.code for v in verify_draft(d, MAVEN, job("java"))}
    assert "implication_weak_chain" in got
    assert verify_draft(d, MAVEN, job("java"), allow_likely=True) == []


def test_graph_unavailable_rejects_item_and_returns_skill_to_gaps() -> None:
    d = faithful(M)
    skill_imply(d, M)
    got = {v.code for v in verify_draft(d, M, job("java"), graph_loader=lambda: None)}
    assert "implication_unavailable" in got
    out = enforce_draft(d, M, job("java"), graph_loader=lambda: None)
    assert not out.failed
    imp = next(i for i in out.items if i.id == "imp1")
    assert imp.decision == "rejected" and [g.canonical for g in out.gaps] == ["java"]
    assert "Java" not in render_text(out, M, graph_loader=lambda: None)


def test_invalid_file_does_not_load(tmp_path: Path) -> None:
    bad = tmp_path / "implications.json"
    bad.write_text("{not json")
    with pytest.raises(ImplicationDataError):
        load_implications(bad)
    assert get_implications() is not None  # shipped file loads


def test_verifier_exception_discards_draft() -> None:
    def boom():  # type: ignore[no-untyped-def]
        raise RuntimeError("x")

    out = enforce_draft(faithful(M), M, job("java"), graph_loader=boom)
    assert out.failed and "verifier_error" in {v.code for v in out.violations}


def test_item_violation_reverts_to_original_text() -> None:
    d = faithful(M)
    it = item(d, M, "Led a team")
    it.op, it.text, it.decision = (
        "rephrase",
        "Led a team of 50 engineers and mentored three juniors.",
        "accepted",
    )
    out = enforce_draft(d, M, job("java"))
    assert not out.failed and {v.code for v in out.violations} == {"new_number"}
    text = render_text(out, M, accepted_only=False)
    assert "50" not in text and "Led a team of 5 engineers" in text
    assert verify_draft(out, M, job("java")) == []


def test_render_rechecks_after_decision_change() -> None:
    d = faithful(M)
    to_imply(
        item(d, M, "Built services"),
        BUL.replace("Spring Boot", "Spring Boot (Java)"),
        "inline_paren",
    )
    assert "Spring Boot (Java)" not in render_text(d, M, job("java"))  # pending: not accepted
    d.items[[i.id for i in d.items].index(item(d, M, "Built services").id)].decision = "accepted"
    assert "Spring Boot (Java)" in render_text(d, M, job("java"))
    d.items[0].text = "Mallory Sample"  # tampering with an accepted name is caught at export
    assert "Mallory" not in render_text(d, M, job("java"))


def test_structural_failure_blocks_render() -> None:
    d = faithful(M)
    item(d, M, "Migrated a monolith").entry_id = "e1"
    with pytest.raises(DraftRejected):
        render_text(d, M)
    assert enforce_draft(d, M).violations[-1].code == FAILED
