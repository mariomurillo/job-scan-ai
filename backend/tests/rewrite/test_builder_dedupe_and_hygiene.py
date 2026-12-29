from __future__ import annotations

from app.parsing import parse_resume
from app.rewrite.engine import generate_draft
from app.rewrite.hygiene import find_skill_insert_slot, normalize_tech_typos
from app.rewrite.structure import build_resume_model
from app.rewrite.types import RewriteOptions
from app.schemas import DraftItem, JobAnalysis
from app.services.rewrite_fact_note_coaching import (
    detect_seniority_tier,
    deterministic_note_suggestions,
)


def test_dedupe_experience_bullets_drops_exact_and_near_duplicates() -> None:
    text = "\n".join(
        [
            "MARIO MURILLO",
            "Senior Software Engineer",
            "mario@example.com | Remote",
            "",
            "SUMMARY",
            "Senior backend engineer designing scalable distributed systems with Go, Java, "
            "PostgreSQL, and cloud infrastructure.",
            "",
            "TECHNICAL SKILLS",
            "Backend: Go, Java, Python, PostgreSQL, Spring Boot, REST APIs, Kubernetes, AWS",
            "",
            "EXPERIENCE",
            "Senior Software Engineer \u2014 Appgate",
            "May 2023 \u2013 Present",
            (
                "- Optimize critical PostgreSQL queries and data access patterns, "
                "cutting execution time from 27 minutes to under 1 second."
            ),
            (
                "- Optimized critical PostgreSQL queries and data access patterns, "
                "cutting execution time from 27 minutes to under 1 second."
            ),
            "- Built AI-enabled engineering workflows using Claude Code and Codex.",
            "- Led migration of production microservices from Java 8 to Java 17.",
            "",
            "EDUCATION",
            "B.E. in Computer Science — University of Quindio | 2005 - 2013",
        ]
    )
    assert len(text) >= 200
    doc = parse_resume(None, None, text)
    model = build_resume_model(doc)
    job = JobAnalysis(text="Senior Software Engineer Go PostgreSQL")
    result = generate_draft(doc, model, job, options=RewriteOptions())

    assert result.draft is not None
    active_bullets = [
        item for item in result.draft.items if item.role == "bullet" and item.op != "drop"
    ]
    pg_bullets = [item for item in active_bullets if "postgresql" in item.text.lower()]
    assert len(pg_bullets) == 1

    drop_changes = [
        change
        for change in result.draft.changes
        if change.op == "drop" and "duplicate" in (change.reason or "").lower()
    ]
    assert drop_changes


def test_compound_typos_repaired_and_grounded() -> None:
    assert (
        normalize_tech_typos("support highvolume travel transactions")
        == "support high-volume travel transactions"
    )
    assert (
        normalize_tech_typos("fulltime endtoend missioncritical system")
        == "full-time end-to-end mission-critical system"
    )


def test_ai_skills_route_to_ai_group_not_databases() -> None:
    items = [
        DraftItem(
            id="s1",
            role="skill_group_label",
            text="Databases & Messaging",
            section="skills",
            op="keep",
        ),
        DraftItem(id="s2", role="skill", text="PostgreSQL", section="skills", op="keep"),
        DraftItem(
            id="s3",
            role="skill_group_label",
            text="AI-Enabled Engineering",
            section="skills",
            op="keep",
        ),
        DraftItem(id="s4", role="skill", text="Claude Code", section="skills", op="keep"),
        DraftItem(id="s5", role="skill_group_label", text="Languages", section="skills", op="keep"),
        DraftItem(id="s6", role="skill", text="English", section="skills", op="keep"),
    ]
    slot = find_skill_insert_slot(items, "large language models", "Large Language Models")
    assert slot == (4, None)


def test_seniority_note_coaching_uses_executive_templates() -> None:
    assert detect_seniority_tier("Senior Software Engineer", None) == "senior_lead"
    assert detect_seniority_tier("Junior Developer", "Software Engineer") == "standard"

    suggestions = deterministic_note_suggestions("Transparency", seniority_tier="senior_lead")
    assert suggestions
    joined = " ".join(item.note for item in suggestions).lower()
    assert "stakeholders" in joined or "trade-offs" in joined
    assert "shared regular status updates" not in joined
