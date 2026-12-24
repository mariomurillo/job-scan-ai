"""draft.implied is recomputed against implications.json, never trusted."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from draft_helpers import SB_CHAIN, faithful, hop, job, make_model  # noqa: E402

from app.rewrite.checker import verify_draft  # noqa: E402
from app.rewrite.enforce import enforce_draft  # noqa: E402
from app.rewrite.evidence import find_evidence  # noqa: E402
from app.schemas import Evidence, ImpliedSkill  # noqa: E402

M = make_model()


def imp(target: str, chain: list, anchor: str) -> ImpliedSkill:  # type: ignore[type-arg]
    ev = Evidence(kind="implied", spans=M.facts.skills.get(anchor, []), chain=chain, anchor=anchor)
    return ImpliedSkill(canonical=target, display=target.title(), importance=0.9, evidence=ev)


def test_genuine_implied_entry_passes() -> None:
    d = faithful(M)
    ev = find_evidence("java", M)
    d.implied = [ImpliedSkill(canonical="java", display="Java", importance=0.9, evidence=ev)]
    assert verify_draft(d, M, job("java")) == []


def test_fabricated_implied_entries_are_rejected_and_go_to_gaps() -> None:
    d = faithful(M)
    d.implied = [
        imp("spring boot", [hop("java", "spring boot")], "spring"),  # inverted, no anchor
        imp("docker", [hop("kubernetes", "docker")], "kubernetes"),  # `related` only
    ]
    got = {v.code for v in verify_draft(d, M, job("docker"))}
    assert got & {"implication_missing", "implication_not_needed"}
    out = enforce_draft(d, M, job("docker"))
    assert not out.failed and all(i.status == "rejected" for i in out.implied)
    assert {
        g.canonical for g in out.gaps
    } == set()  # both targets are direct evidence in the resume


def test_wrong_chain_for_real_target() -> None:
    d = faithful(M)
    d.implied = [imp("java", [hop("spring boot", "java")], "spring boot")]
    assert "implication_missing" in {v.code for v in verify_draft(d, M, job("java"))}
    d.implied = [imp("java", SB_CHAIN, "spring boot")]
    assert verify_draft(d, M, job("java")) == []
