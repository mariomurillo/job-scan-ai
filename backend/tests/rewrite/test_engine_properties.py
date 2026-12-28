"""Property tests of the engine: always verified, nothing invented, order preserved."""

import re

from engine_helpers import JD_JAVA, JD_NONE, JD_SHORT, RESUME, rendered, run, tokens
from hypothesis import given, settings
from hypothesis import strategies as st
from synth_resumes import synth_resume

from app.rewrite.checker import verify_draft
from app.rewrite.recency import chronological_entry_ids
from app.rewrite.types import RewriteOptions

JDS = [JD_JAVA, JD_NONE, JD_SHORT]
OPTS = [RewriteOptions(), RewriteOptions(surface_implied=False), RewriteOptions(condense=True)]


TEMPLATE = {
    "summary",
    "professional",
    "experience",
    "skills",
    "technical",
    "education",
    "certifications",
    "training",
    "awards",
    "projects",
    "experienced",
    "with",
    "and",
    "core",
    "strengths",
    "in",
    "tech",
    "stack",
    "present",
    "additional",
    "information",
    "-",
}


def _nums(text: str) -> set[str]:
    return set(re.findall(r"\d[\d,.]*%?", text))


@settings(max_examples=40, deadline=None)
@given(st.integers(0, 500), st.sampled_from(JDS), st.sampled_from(OPTS))
def test_draft_always_verified_and_adds_no_facts(seed: int, jd: str, opts: RewriteOptions) -> None:
    doc, model, job, res = run(synth_resume(seed), jd, opts)
    if not res.ok:
        assert res.refusal is not None and res.draft is None or res.refusal
        return
    d = res.draft
    assert d is not None and not d.failed and d.violations == []
    assert verify_draft(d, model, job, complete=True) == []
    out = rendered(res, doc, model, job)
    assert _nums(out) <= _nums(doc.text)  # no number or date that the resume lacks
    targets: set[str] = set()
    for i in d.implied:
        targets |= tokens(i.display)
    assert tokens(out) <= tokens(doc.text) | TEMPLATE | targets  # no new word at all


@settings(max_examples=30, deadline=None)
@given(st.integers(0, 300), st.sampled_from(JDS))
def test_order_of_entries_and_sections_unchanged(seed: int, jd: str) -> None:
    doc, model, job, res = run(synth_resume(seed), jd)
    if not res.ok:
        return
    assert res.draft is not None
    ent = [i.entry_id for i in res.draft.items if i.entry_id]
    firsts = [e for n, e in enumerate(ent) if n == 0 or ent[n - 1] != e]
    assert firsts == chronological_entry_ids(model)
    heads = [i.text for i in res.draft.items if i.role == "heading"]
    order = [
        "Professional Summary",
        "Technical Skills",
        "Skills",
        "Professional Experience",
        "Projects",
        "Education",
        "Certifications",
        "Certifications, Training & Awards",
        "Additional Information",
    ]
    assert heads == [h for h in order if h in heads]


@settings(max_examples=20, deadline=None)
@given(st.integers(0, 200), st.sampled_from(JDS))
def test_deterministic_json(seed: int, jd: str) -> None:
    a = run(synth_resume(seed), jd)[3].model_dump_json()
    b = run(synth_resume(seed), jd)[3].model_dump_json()
    assert a == b


def test_source_stems_survive_without_condense() -> None:
    doc, model, job, res = run(RESUME, JD_JAVA)
    assert tokens(doc.text) - {"summary", "experience", "skills", "education"} <= tokens(
        rendered(res, doc, model, job)
    ) | {t for t in tokens(doc.text) if t.isupper()} | {"-"}


def test_bullets_stay_in_their_entry() -> None:
    _, model, _, res = run(RESUME, JD_JAVA)
    assert res.draft is not None
    for it in res.draft.items:
        if it.role == "bullet":
            assert all(model.spans[s].entry_id == it.entry_id for s in it.sources)
