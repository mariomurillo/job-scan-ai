"""Unit tests for Pillars A-D: skills hygiene, soft-skill phrasing, and skills audit."""

from typing import Literal

import pytest

from app.errors import AppError
from app.llm.prompt import SYSTEM_PROMPT
from app.parsing import parse_resume
from app.rewrite.confirmable import safe_display
from app.rewrite.fact_skills import mentions
from app.rewrite.llm_prompt import BULLET_POLISH_INSTRUCTIONS
from app.rewrite.skills_audit import find_unbacked_skills
from app.rewrite.structure import build_resume_model
from app.rewrite.user_facts import _check_redundant_bullet, _check_statement
from app.schemas import Change, DraftItem, ResumeDraft, ResumeModel, UserFact
from app.schemas.job import JobAnalysis, JobSkill


def _skill(
    display: str,
    category: Literal["hard", "soft"] = "hard",
    canonical: str | None = None,
) -> JobSkill:
    return JobSkill(
        canonical=canonical if canonical is not None else display.lower(),
        display=display,
        category=category,
        jd_count=1,
        importance=0.8,
    )


def test_structure_skills_preserves_parens_and_rejoins_wraps() -> None:
    text = (
        "Jane Doe\n"
        "jane.doe@example.com | Berlin\n\n"
        "Experience\n"
        "Senior Backend Engineer - Acme Corp\n"
        "2021 - Present\n"
        "- Built distributed backend services in Java and PostgreSQL for high-traffic APIs.\n\n"
        "Technical Skills\n"
        "Java (Core Java, Advanced Java, ORM), "
        "AI Agents (Skills, Claude Code, Codex, MCPs)\n"
        "Object-\n"
        "Oriented, Exception\n"
        "Handling, designing and\n"
        "building systems, SQL Query\n"
        "Optimization\n"
    )
    doc = parse_resume(None, None, text)
    model = build_resume_model(doc)
    skill_texts = [
        model.spans[sid].text for sid in model.skills if model.spans[sid].kind == "skill_item"
    ]

    assert "Object-" not in skill_texts
    assert "designing and" not in skill_texts
    assert "Claude" not in skill_texts
    assert "Code" not in skill_texts
    assert any("Java (Core Java, Advanced Java, ORM)" in s for s in skill_texts)
    assert any("AI Agents (Skills, Claude Code, Codex, MCPs)" in s for s in skill_texts)
    assert any("Exception" in s and "Handling" in s for s in skill_texts)
    assert any("SQL Query" in s and "Optimization" in s for s in skill_texts)


def test_confirmable_rejects_jd_prose_noise_and_typos() -> None:
    jd_text = (
        "Architect features and services, designing and building systems, "
        "setting code standards, automating infrastructure, RDMS, credit, platform, "
        "ecosystems, NewRelic, SQS, Transactional Outbox"
    )
    job = JobAnalysis(text=jd_text)

    rejected = [
        "Architect features and services",
        "designing and building systems",
        "setting code standards",
        "automating infrastructure",
        "RDMS",
        "credit",
        "platform",
        "ecosystems",
    ]
    for name in rejected:
        assert safe_display(_skill(name, "hard"), job) is False, name

    for name in ["NewRelic", "SQS", "Transactional Outbox"]:
        assert safe_display(_skill(name, "hard"), job) is True, name

    assert "omit verb-led responsibility clauses" in SYSTEM_PROMPT.lower()


def test_soft_skill_natural_forms_verbless_and_redundancy() -> None:
    transparency_soft = _skill("Transparency", "soft", canonical="transparency")
    prioritization_soft = _skill("Prioritization", "soft", canonical="prioritization")
    transparency_hard = _skill("Transparency", "hard", canonical="transparency")

    assert mentions("Shared clear updates transparently with the team.", transparency_soft) is True
    assert mentions("Prioritized critical backlog items with product.", prioritization_soft) is True
    assert mentions("Used transparent proxies in Go.", transparency_hard) is False
    assert "Demonstrated <Skill> by..." in BULLET_POLISH_INSTRUCTIONS

    job = JobAnalysis(
        text="Looking for transparency in engineering teams.",
        skills=[transparency_soft],
    )
    model = ResumeModel(source_sha256="abc")
    with pytest.raises(AppError) as exc_info:
        _check_statement(
            "Commitment to the platform and transparency features implemented.",
            transparency_soft,
            job,
            model,
        )
    assert exc_info.value.code == "fact_format"

    base = ResumeDraft(model_sha256="abc")
    existing = [
        UserFact(
            id="f1",
            canonical="transparency",
            target="bullet",
            entry_ids=["e1"],
            statement="Shared weekly roadmap updates transparently with engineering stakeholders.",
            attested=True,
            created_at="2026-01-01T00:00:00Z",
        )
    ]
    with pytest.raises(AppError) as dup_exc:
        _check_redundant_bullet(
            "Shared weekly roadmap updates transparently with product stakeholders.",
            "e1",
            base,
            existing,
        )
    assert dup_exc.value.code == "fact_redundant_bullet"

    _check_redundant_bullet(
        "Automated deployment verification checks for backend release pipelines.",
        "e1",
        base,
        existing,
    )


def test_find_unbacked_skills_flags_skills_only_items() -> None:
    items = [
        DraftItem(
            id="s1",
            section="skills",
            role="skill",
            text="Java (Core Java, ORM)",
            op="keep",
        ),
        DraftItem(
            id="s2",
            section="skills",
            role="skill",
            text="PostgreSQL",
            op="keep",
        ),
        DraftItem(
            id="s3",
            section="skills",
            role="skill",
            text="GitLab",
            op="user_fact",
            user_fact_id="u1",
        ),
        DraftItem(
            id="s4",
            section="skills",
            role="skill",
            text="Elasticsearch",
            op="imply",
        ),
        DraftItem(
            id="s5",
            section="skills",
            role="skill",
            text="Prometheus",
            op="keep",
        ),
        DraftItem(
            id="b1",
            section="experience",
            entry_id="e1",
            role="bullet",
            text="Built backend services in Java and optimized PostgreSQL queries.",
            op="keep",
        ),
    ]
    changes = [
        Change(id="c_u1", op="user_fact", item_ids=["s3"]),
        Change(id="c_imp_1", op="imply", item_ids=["s4"]),
    ]

    unbacked = find_unbacked_skills(items, changes)
    assert [u.text for u in unbacked] == ["GitLab", "Elasticsearch", "Prometheus"]
    by_text = {u.text: u for u in unbacked}
    assert by_text["GitLab"].user_fact_id == "u1"
    assert by_text["GitLab"].change_id == "c_u1"
    assert by_text["Elasticsearch"].change_id == "c_imp_1"
    assert by_text["Prometheus"].change_id is None
