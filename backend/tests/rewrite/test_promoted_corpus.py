"""Plan 19d: synthetic corpus of promoted jobs (positives and negatives; txt, DOCX, PDF)."""

import pytest
from noinv_helpers import invented
from promote_corpus_helpers import (
    FORMATS,
    JOB,
    NEGATIVES,
    POSITIVES,
    draft_of,
    header_blob,
    model_of,
)

from app.rewrite.builder import format_date_range
from app.rewrite.checker import verify_draft
from app.rewrite.export import export_draft
from app.rewrite.recency import chronological_entry_ids
from app.rewrite.trust import assess_trust

PARAMS = [pytest.param(p, f, id=f"{p.id}-{f}") for p in POSITIVES for f in FORMATS]
NEG = [pytest.param(n, f, id=f"{n.id}-{f}") for n in NEGATIVES for f in FORMATS]


@pytest.mark.parametrize(("case", "fmt"), PARAMS)
def test_positive_model(case, fmt: str) -> None:  # type: ignore[no-untyped-def]
    _, m = model_of(fmt, case.text)
    promoted = [e.id for e in m.experience if e.promoted]
    assert promoted == case.promoted
    p1 = next(e for e in m.experience if e.id == "p1")
    assert "Globex" in header_blob(m, p1) if case.id != "P_ONLY_PROMOTED" else True
    assert len(p1.bullets) >= 1
    if fmt == "txt":
        assert len(p1.bullets) == case.bullets
    ids = [e.id for e in m.experience]
    assert (ids[0] == "p1") == (case.position == "first")
    assert m.model_version == 3


@pytest.mark.parametrize(("case", "fmt"), PARAMS)
def test_positive_trust_and_draft(case, fmt: str) -> None:  # type: ignore[no-untyped-def]
    doc, m = model_of(fmt, case.text)
    trust = assess_trust(doc, m)
    assert trust.ok and "experience_promoted" in {w.code for w in trust.warnings}
    draft = draft_of(doc, m)
    assert not verify_draft(draft, m, JOB, complete=True)
    out = export_draft(draft, m, "txt", "x").data.decode("utf-8")
    assert not {k: v for k, v in invented(out, doc.text).items() if v}
    by_id = {e.id: e for e in m.experience}
    pos = [
        out.find(format_date_range(m.spans[by_id[eid].dates].text))
        for eid in chronological_entry_ids(m)
        if by_id[eid].dates
    ]
    assert pos == sorted(pos) and -1 not in pos  # reverse-chronological order, nothing lost


@pytest.mark.parametrize(("case", "fmt"), NEG)
def test_negative_not_promoted(case, fmt: str) -> None:  # type: ignore[no-untyped-def]
    doc, m = model_of(fmt, case.text)
    assert not any(e.promoted for e in m.experience)
    assert [e.id for e in m.experience] == ["e1", "e2"]
    if fmt == "txt" and case.skipped:
        assert case.skipped in m.promotion_skipped
    assert "experience_promoted" not in {w.code for w in assess_trust(doc, m).warnings}
    assert not verify_draft(draft_of(doc, m), m, JOB, complete=True)
