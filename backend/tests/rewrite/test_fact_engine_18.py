"""Plan 18c acceptance: AI-skill facts as a bullet and as a skills entry."""

from fact18_helpers import E2, JPA, gen, mk, text_of


def test_ai_skill_as_bullet_is_last_of_its_entry_and_counted() -> None:
    base, f = gen([]), mk(canonical="jpa/hibernate", statement=JPA, entry_ids=[E2])
    res = gen([f])
    its = res.draft.items
    ui = next(i for i in its if i.user_fact_id == f.id)
    assert [i for i in its if i.entry_id == E2][-1].id == ui.id and ui.text == JPA
    assert "jpa/hibernate" in {g.canonical for g in base.draft.gaps}
    assert "jpa/hibernate" not in {g.canonical for g in res.draft.gaps}
    assert res.scores.after_accepted > base.scores.after_accepted
    assert res.scores.after_resume_only <= res.scores.after_accepted


def test_ai_skill_as_skills_prints_exactly_the_display_last() -> None:
    f = mk(canonical="jpa/hibernate", target="skills", statement=None)
    res = gen([f])
    skills = [i for i in res.draft.items if i.role == "skill"]
    assert skills[-1].text == "JPA/Hibernate" and skills[-1].user_fact_id == f.id
    out = text_of(res.draft, [f])
    line = next(ln for ln in out.splitlines() if "JPA/Hibernate" in ln)
    assert line.endswith(", JPA/Hibernate") and "Acme" not in line


def test_skills_fact_without_skills_section_is_skipped_not_fatal() -> None:
    from draft_helpers import RESUME
    from fact18_helpers import JOB

    from app.parsing import parse_resume
    from app.rewrite import build_resume_model
    from app.rewrite.engine import generate_draft

    f = mk(canonical="jpa/hibernate", target="skills", statement=None)
    text = RESUME[: RESUME.index("SKILLS")]
    doc = parse_resume(None, None, text)
    res = generate_draft(doc, build_resume_model(doc), JOB, user_facts=[f])
    assert res.ok and not any(i.op == "user_fact" for i in res.draft.items)


def test_attested_bullet_cleanup_is_pending_and_verified() -> None:
    from fact18_helpers import JPA, codes

    fact = mk(canonical="jpa/hibernate", statement="I did feedback about JPA/Hibernate mappings.")
    draft = gen([fact]).draft
    item = next(i for i in draft.items if i.user_fact_id == fact.id)

    assert item.op == "rephrase" and item.origin == "engine"
    assert item.text == "Provided feedback about JPA/Hibernate mappings."
    assert item.decision == "pending"
    assert not codes(draft, [fact])
    assert JPA not in item.text
