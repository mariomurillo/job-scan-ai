"""Every export format of every corpus resume goes back through our own parser (plan 16g)."""

import re

import pytest
from noinv_helpers import OK_CASES, invented, load

from app.checks import run_checks
from app.nlp import analyze_job, normalize_text
from app.parsing import parse_resume
from app.rewrite import build_resume_model
from app.rewrite.export import export_draft
from app.rewrite.export.pdf import pdf_available
from app.rewrite.recency import chronological_entry_ids
from app.rewrite_api_schemas import RewritePatch
from app.services import rewrite_decisions as dec

FORMATS = ["docx", "txt", "md", *(["pdf"] if pdf_available() else [])]
PAIRS = [(c, f) for c in OK_CASES for f in FORMATS]


def _reparse(fmt: str, data: bytes):  # type: ignore[no-untyped-def]
    if fmt in ("txt", "md"):
        text = data.decode("utf-8")
        if fmt == "md":  # plain markup only: headings, bold/italic, escaped specials, double space
            text = re.sub(r"^#+ ", "", text.replace("**", ""), flags=re.M)
            text = re.sub(r"\*([^*\n]+)\*", r"\1", text)
            text = re.sub(r"\\([\\`*<>\[\]])", r"\1", text)
            text = re.sub(r" +$", "", text, flags=re.M)
        return parse_resume(None, None, text)
    return parse_resume(data, f"x.{fmt}", None)


@pytest.mark.parametrize(("case", "fmt"), PAIRS, ids=[f"{c.id}-{f}" for c, f in PAIRS])
def test_export_roundtrip(case, fmt: str) -> None:  # type: ignore[no-untyped-def]
    doc, model, job, draft = load(case)
    draft = dec.apply_patch(draft, RewritePatch(accept_all=True), model, job, allow_likely=False)
    data = export_draft(draft, model, fmt, "resume-tailored-x", "A4").data  # type: ignore[arg-type]
    out = _reparse(fmt, data)
    out_model = build_resume_model(out)

    # same experience skeleton in reverse-chronological order, nothing invented, contact intact
    def _t(m):  # type: ignore[no-untyped-def]
        by_id = {e.id: e for e in m.experience}
        return [
            tuple(
                " ".join(m.spans[s].text.split()) if s else None
                for s in (by_id[eid].title, by_id[eid].company)
            )
            for eid in chronological_entry_ids(m)
        ]

    assert _t(out_model) == _t(model)
    bad = {k: v for k, v in invented(out.text, doc.text).items() if v}
    assert not bad, bad
    assert set(out.contact.emails) == set(doc.contact.emails)
    if fmt in ("docx", "pdf"):
        lay = out.layout
        assert lay is not None and (lay.column_count, lay.table_count, lay.image_count) == (1, 0, 0)
        res = run_checks(out, analyze_job(normalize_text(case.jd), None, None))
        bad_fmt = [r.id for r in res if r.group == "formatting" and r.status == "fail"]
        assert bad_fmt == []
