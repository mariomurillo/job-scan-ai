"""Engine behaviour: gates, implications, summary, reorder, gaps, options (plan 16c)."""

from engine_helpers import JD_JAVA, JD_NONE, JD_SHORT, RESUME, rendered, run

from app.rewrite.checker import verify_draft
from app.rewrite.types import REFUSAL_LANGUAGE, REFUSAL_TRUST, RewriteOptions


def test_implication_spring_boot_to_java() -> None:
    doc, model, job, res = run(RESUME, JD_JAVA)
    assert res.ok and res.draft is not None and res.scores is not None
    assert [i.canonical for i in res.draft.implied] == ["java"]
    assert "java" not in {g.canonical for g in res.draft.gaps}
    assert {"terraform", "aws"} <= {g.canonical for g in res.draft.gaps}
    text = rendered(res, doc, model, job)
    assert "Java" in text.split()
    assert res.scores.after_all > res.scores.before
    assert res.draft.violations == []
    assert verify_draft(res.draft, model, job, complete=True) == []


def test_rejected_implication_leaves_no_java() -> None:
    doc, model, job, res = run(RESUME, JD_JAVA)
    assert res.draft is not None
    for it in res.draft.items:
        if it.op == "imply":
            it.decision = "rejected"
    text = rendered(res, doc, model, job)
    assert "Java" not in text


def test_inline_paren_form_when_anchor_only_in_bullet() -> None:
    text = RESUME.replace(", Git\nTools: Docker, Kubernetes, Git, Spring Boot", ", Git")
    text = text.replace(
        "Tools: Docker, Kubernetes, Git, Spring Boot", "Tools: Docker, Kubernetes, Git"
    )
    _, _, _, res = run(text, JD_JAVA)
    assert res.draft is not None
    forms = {i.implication.form for i in res.draft.items if i.implication}
    assert forms <= {"inline_paren", "skills_item", "summary_paren"} and forms


def test_likely_disabled_by_default_and_options_roundtrip() -> None:
    opts = RewriteOptions()
    assert opts.allow_likely is False and opts.condense is False and opts.page_size == "A4"
    _, _, _, res = run(RESUME, JD_JAVA, RewriteOptions(surface_implied=False))
    assert res.draft is not None
    assert [i.canonical for i in res.draft.implied] == ["java"]
    assert not any(i.op == "imply" for i in res.draft.items)


def test_no_match_resume_no_gain_and_no_content_changes() -> None:
    _, _, _, res = run(RESUME, JD_NONE)
    assert res.ok and res.draft is not None and res.scores is not None
    assert res.scores.message_code in ("no_gain", "small_gain")
    assert res.draft.implied == []
    content = {"compose_summary", "imply", "surface", "rephrase", "drop"}
    assert not [c for c in res.draft.changes if c.op in content]
    assert len(res.draft.gaps) >= 3
    assert "not a guarantee" in res.scores.message


def test_headline_only_with_real_title() -> None:
    _, _, _, res = run(RESUME, JD_SHORT)
    assert res.draft is not None
    heads = [i for i in res.draft.items if i.role == "headline"]
    assert all(h.text in ("Senior Backend Engineer", "Backend Developer") for h in heads)
    _, _, _, res2 = run(RESUME, JD_SHORT, title="Chief Marine Biologist")
    assert res2.draft is not None
    assert not [i for i in res2.draft.items if i.role == "headline"]
    assert "job_title" in {g.canonical for g in res2.draft.gaps}


def test_trust_and_language_gates_refuse_without_raising() -> None:
    _, _, _, res = run(BLOB, JD_JAVA)
    assert not res.ok and res.refusal in (REFUSAL_TRUST, REFUSAL_LANGUAGE) and res.draft is None
    es = RESUME_ES
    _, _, _, res2 = run(es, JD_JAVA)
    assert not res2.ok and res2.refusal in (REFUSAL_TRUST, REFUSAL_LANGUAGE)


def test_condense_off_by_default_and_reviewable_when_on() -> None:
    long = RESUME.replace(
        "- Wrote automated tests with pytest.",
        "- Maintained the office plants and the printer.\n" * 1,
    )
    _, _, _, off = run(long, JD_JAVA)
    assert off.draft is not None and not off.draft.dropped
    _, _, _, on = run(long, JD_JAVA, RewriteOptions(condense=True, max_pages_hint=0))
    assert on.draft is not None
    assert all(c.decision == "pending" for c in on.draft.changes if c.op == "drop")


RESUME_ES = (
    "Maria Ejemplo\nmaria@example.com\n\nRESUMEN\nIngeniera con experiencia en desarrollo de "
    "servicios para pagos y bancos, con enfoque en calidad y mejora continua del producto.\n\n"
    "EXPERIENCIA\nIngeniera, Empresa Uno, 2018 - 2022\n- Desarrollo de servicios para clientes "
    "y equipos de trabajo en varios paises de la region con buenos resultados.\n"
)

BLOB = " ".join(["worked on things and handled many tasks for several teams"] * 6)
