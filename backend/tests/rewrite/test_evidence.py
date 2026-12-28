"""find_evidence: direct, implied (with provenance chain) or none (plan 16b3)."""

import json
import time
from pathlib import Path

from app.nlp.implications import load_implications
from app.parsing import parse_resume
from app.rewrite import build_resume_model
from app.rewrite.evidence import find_evidence
from app.schemas import ResumeModel


def model(skills: str, bullets: str = "") -> ResumeModel:
    text = (
        "Jane Doe\njane@example.com\n\nEXPERIENCE\nEngineer | Acme | 2020 - 2023\n"
        "\u2022 Worked with teams on several internal projects for the company\n"
        "\u2022 Wrote documentation and supported colleagues during releases\n"
        f"{bullets}\n\nSKILLS\n{skills}\n"
    )
    return build_resume_model(parse_resume(None, None, text))


def test_direct() -> None:
    ev = find_evidence("java", model("Java, Git"))
    assert ev.kind == "direct" and ev.spans and not ev.chain


def test_implied_two_hops_strong() -> None:
    m = model("Spring Boot, Docker")
    ev = find_evidence("java", m)
    assert ev.kind == "implied" and ev.anchor == "spring boot"
    assert [(h.source, h.target) for h in ev.chain] == [
        ("spring boot", "spring"),
        ("spring", "java"),
    ]
    assert all(s in m.spans for s in ev.spans) and ev.spans == m.facts.skills["spring boot"]


def test_reverse_direction_none() -> None:
    assert find_evidence("spring boot", model("Java")).kind == "none"
    assert find_evidence("postgresql", model("SQL")).kind == "none"
    assert find_evidence("github", model("Git")).kind == "none"


def test_related_none() -> None:
    assert find_evidence("docker", model("Kubernetes")).kind == "none"


def test_likely_disabled_by_default() -> None:
    m = model("Maven")
    assert find_evidence("java", m).kind == "none"
    ev = find_evidence("java", m, allow_likely=True)
    assert ev.kind == "implied" and ev.chain[0].tier == "likely"


def test_stem_or_other_anchor_none() -> None:
    # "Pythons" only matches by stem (never recorded in facts.skills) -> no anchor
    m = model("Pythonic things, Pythons")
    assert "python" not in m.facts.skills
    assert find_evidence("programming", m).kind == "none"
    assert find_evidence("pandas", model("Pythons")).kind == "none"


def test_soft_and_unknown_canonical_none() -> None:
    assert find_evidence("leadership", model("Java")).kind == "none"
    assert find_evidence("zzz", model("Java")).kind == "none"


def test_choice_deterministic_fewest_hops_then_first_in_resume() -> None:
    # aws is implied by s3 and by ec2 (1 hop each): the one appearing first in the CV wins
    a = find_evidence("aws", model("EC2, S3"))
    b = find_evidence("aws", model("S3, EC2"))
    assert (a.anchor, b.anchor) == ("ec2", "s3")
    assert a == find_evidence("aws", model("EC2, S3"))


def test_strict_mode_without_graph(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import app.rewrite.evidence as ev

    monkeypatch.setattr(ev, "get_implications", lambda: None)
    assert find_evidence("java", model("Spring Boot")).kind == "none"
    assert find_evidence("java", model("Java")).kind == "direct"


def test_custom_graph_and_speed(tmp_path: Path) -> None:
    p = tmp_path / "g.json"
    p.write_text(
        json.dumps(
            {
                "version": "t",
                "family_pairs": [],
                "relations": [
                    {
                        "from": "spring boot",
                        "to": "spring",
                        "kind": "implies",
                        "tier": "strong",
                        "why": "x" * 20,
                    }
                ],
            }
        )
    )
    g = load_implications(p)
    m = model("Spring Boot")
    assert find_evidence("spring", m, graph=g).kind == "implied"
    assert find_evidence("java", m, graph=g).kind == "none"
    import os

    t = time.perf_counter()
    for _ in range(200):
        find_evidence("java", m)
    budget = 0.005 if os.environ.get("CI") else 0.001
    assert (time.perf_counter() - t) / 200 < budget
