"""Plan 18c: the checker recomputes a user fact against the job and fails closed."""

import pytest
from fact18_helpers import E1, E2, JOB, JPA, MODEL, TF, codes, gen, mk, text_of

from app.rewrite.render import render_text


def _sk(job, canonical):  # type: ignore[no-untyped-def]
    return next(s for s in job.skills if s.canonical == canonical)


def _job(canonical="jpa/hibernate", **upd):  # type: ignore[no-untyped-def]
    j = JOB.model_copy(deep=True)
    for k, v in upd.items():
        setattr(_sk(j, canonical), k, v)
    return j


def _bullet():  # type: ignore[no-untyped-def]
    return mk(canonical="jpa/hibernate", statement=JPA)


def _skills():  # type: ignore[no-untyped-def]
    return mk(canonical="jpa/hibernate", target="skills", statement=None, entry_ids=[E1])


def test_valid_fact_prints_only_the_safe_display() -> None:
    f = _skills()
    out = text_of(gen([f]).draft, [f])
    assert out.count("JPA/Hibernate") == 1
    assert not codes(gen([f]).draft, [f])


def test_fact_text_follows_job_display_not_stored_json() -> None:
    f = _skills().model_copy(update={"display": "Stale name"})
    assert "Stale name" not in text_of(gen([f]).draft, [f])  # stored display never printed


TAMPER_JOB = [
    ("removed", lambda: _job_without()),
    ("other_category", lambda: _job(category="other")),
    ("dangerous", lambda: _job(display="10 years experience")),
    ("contact", lambda: _job(display="a@b.co")),
]


def _job_without():  # type: ignore[no-untyped-def]
    j = JOB.model_copy(deep=True)
    j.skills = [s for s in j.skills if s.canonical != "jpa/hibernate"]
    return j


@pytest.mark.parametrize("name,mkjob", TAMPER_JOB)
@pytest.mark.parametrize("make", [_bullet, _skills])
def test_job_changes_fail_closed(name, mkjob, make) -> None:  # type: ignore[no-untyped-def]
    f = make()
    draft = gen([f]).draft
    job = mkjob()
    assert "user_fact_mismatch" in codes(draft, [f], job)
    out = render_text(draft, MODEL, job, user_facts=[f])
    assert "10 years" not in out and "a@b.co" not in out and "Hibernate" not in out


def test_job_none_fails_closed() -> None:
    f = _skills()
    draft = gen([f]).draft
    assert "user_fact_mismatch" in codes(draft, [f], None)
    assert "Hibernate" not in render_text(draft, MODEL, None, user_facts=[f])


def _edit(f, **kw):  # type: ignore[no-untyped-def]
    return f.model_copy(update=kw)


TAMPER_FACT = [
    ("display", lambda f: _edit(f, display="Something else")),
    ("fps_altered", lambda f: _edit(f, entry_fps=["0" * 16] * len(f.entry_ids))),
    ("fps_length", lambda f: _edit(f, entry_fps=["0" * 16, "1" * 16])),
    ("other_entry", lambda f: _edit(f, entry_ids=[E2])),
    ("missing_entry", lambda f: _edit(f, entry_ids=["e99"])),
    ("four_entries", lambda f: _edit(f, entry_ids=[E1, E2, "e3", "e4"])),
]


@pytest.mark.parametrize("name,tamper", TAMPER_FACT)
@pytest.mark.parametrize("make", [_bullet, _skills])
def test_fact_tampering_fails_closed(name, tamper, make) -> None:  # type: ignore[no-untyped-def]
    f = make()
    draft = gen([f]).draft
    bad = tamper(f)
    assert "user_fact_mismatch" in codes(draft, [bad])
    assert "Hibernate" not in render_text(draft, MODEL, JOB, user_facts=[bad])


def test_item_edits_fail_closed() -> None:
    f = _bullet()
    d = gen([f]).draft.model_copy(deep=True)
    ui = next(i for i in d.items if i.op == "user_fact")
    ui.text += " and more"
    assert "user_fact_mismatch" in codes(d, [f])
    ui.text = JPA
    ui.entry_id = E2
    assert "user_fact_mismatch" in codes(d, [f])
    assert JPA not in render_text(d, MODEL, JOB, user_facts=[f])


def test_skills_fact_item_carries_no_entry() -> None:
    f = _skills()
    ui = next(i for i in gen([f]).draft.items if i.op == "user_fact")
    assert ui.entry_id is None and ui.text == "JPA/Hibernate"
    assert TF not in text_of(gen([f]).draft, [f])
