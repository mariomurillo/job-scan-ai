"""Engine over the golden resumes (synthetic, in the repo): plan 16c acceptance criteria."""

import re
import sys
from pathlib import Path

import pytest
from engine_helpers import tokens

from app.nlp import analyze_job, normalize_text
from app.rewrite import build_resume_model
from app.rewrite.checker import verify_draft
from app.rewrite.engine import generate_draft
from app.rewrite.recency import chronological_entry_ids
from app.rewrite.render import render_text

sys.path.insert(0, str(Path(__file__).parents[1] / "golden"))
from golden_support import case_ids, job_text, load_resume  # noqa: E402

TEMPLATE = {
    "summary", "professional", "experience", "skills", "technical", "education",
    "certifications", "training", "awards", "projects", "experienced", "with", "and",
    "core", "strengths", "in", "tech", "stack", "present", "additional", "information", "-",
}  # fmt: skip


@pytest.mark.parametrize("case", case_ids())
def test_golden_case(case: str) -> None:
    doc = load_resume(case)
    model = build_resume_model(doc)
    job = analyze_job(normalize_text(job_text(case)), None, None)
    res = generate_draft(doc, model, job)
    if not res.ok:
        assert res.refusal in ("rewrite_trust_gate", "rewrite_language_gate")
        assert res.draft is None
        return
    assert res.draft is not None and res.scores is not None
    assert verify_draft(res.draft, model, job, complete=True) == []
    assert res.scores.after_all >= res.scores.before
    out = render_text(res.draft, model, job, accepted_only=False)
    nums = lambda t: set(re.findall(r"\d[\d,.]*", t))  # noqa: E731
    assert nums(out) <= nums(doc.text)
    targets = {w for i in res.draft.implied for w in tokens(i.display)}
    assert tokens(out) <= tokens(doc.text) | TEMPLATE | targets
    ents = [i.entry_id for i in res.draft.items if i.entry_id]
    firsts = [e for n, e in enumerate(ents) if n == 0 or ents[n - 1] != e]
    assert firsts == chronological_entry_ids(model)
    assert tokens(doc.text) - {"present"} <= tokens(out) | {
        t for t in tokens(doc.text) if len(t) < 2
    }
    again = generate_draft(doc, model, job)
    assert again.model_dump_json() == res.model_dump_json()
