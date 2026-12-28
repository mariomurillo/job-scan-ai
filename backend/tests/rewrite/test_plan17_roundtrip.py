"""Plan 17f verifier: export -> parse_resume -> run_checks versus the report items."""

import pytest
from p17_helpers import JD, accept_all, long_no_address, make_loc, verify
from page_helpers import pdf_pages

from app.checks import run_checks
from app.nlp import analyze_job, normalize_text
from app.parsing import parse_resume
from app.rewrite import build_resume_model
from app.rewrite.engine import generate_draft
from app.rewrite.export import export_draft
from app.rewrite.export.density import density_of
from app.rewrite.export.layout import build_layout
from app.rewrite.export.pdf import pdf_available, to_pdf
from app.rewrite.fit_pages import refresh
from app.rewrite.render import render_text
from app.rewrite.report_items import build_report_items
from app.rewrite.user_location import location_text

pytestmark = pytest.mark.skipif(not pdf_available(), reason="reportlab not installed")


def _source():  # type: ignore[no-untyped-def]
    """A real 3-page PDF scan of a synthetic 1.2k-word resume with no address."""
    from draft_helpers import faithful

    text = long_no_address()
    doc0 = parse_resume(None, None, text)
    model0 = build_resume_model(doc0)
    job = analyze_job(normalize_text(JD), "Senior Backend Engineer", None)
    d = verify(faithful(model0), model0, job, None)
    blocks = build_layout(d, model0)
    pdf = to_pdf(blocks, "A4", "normal")
    doc = parse_resume(pdf, "cv.pdf", None)
    assert doc.page_count == 3 and not doc.contact.has_address
    return doc, build_resume_model(doc), job


def _scenario(which: str):  # type: ignore[no-untyped-def]
    doc, model, job = _source()
    loc = make_loc(doc)
    res = generate_draft(doc, model, job, user_location=loc)
    assert res.ok and res.draft is not None and res.length and res.pages
    d = res.draft.model_copy(deep=True)
    for c in d.changes:
        keep = {
            "all": True,
            "loc": c.op == "user_contact",
            "drops": c.op in ("drop", "user_contact"),
            "density": c.id in ("c_density", "c_location"),
            "none": c.op == "user_contact",
        }[which]
        c.decision = "accepted" if keep else "rejected"
        for i in d.items:
            if i.id in c.item_ids:
                i.decision = c.decision
    checked = verify(d, model, job, loc)
    assert not checked.failed
    return doc, model, job, loc, res, checked


SCEN = ["all", "loc", "drops", "density", "none"]


@pytest.mark.parametrize("which", SCEN)
@pytest.mark.parametrize("fmt", ["docx", "pdf", "txt"])
def test_export_rescan_matches_estimates_and_items(which: str, fmt: str) -> None:
    doc, model, job, loc, res, d = _scenario(which)
    dens = density_of(d)
    proposed = res.pages.density_change_id is not None
    assert dens == ("compact" if proposed and which in ("all", "density") else "normal")
    data = export_draft(d, model, fmt, "x", "A4", dens).data  # type: ignore[arg-type]
    re_doc = (
        parse_resume(None, None, data.decode()) if fmt == "txt"
        else parse_resume(data, f"x.{fmt}", None)
    )  # fmt: skip
    rescan = {r.id: r for r in run_checks(re_doc, job)}
    preview = render_text(d, model, job, accepted_only=True, user_location=loc)
    length, pages = refresh(res.length, res.pages, d, model, preview, "A4")
    assert length is not None and pages is not None
    if fmt == "txt":
        assert re_doc.word_count == length.words_after_accepted
    else:
        assert abs(re_doc.word_count - length.words_after_accepted) <= max(
            2, 0.02 * length.words_after_accepted)  # fmt: skip
    assert location_text(loc) in preview
    assert (rescan["searchability.contact_address"].status == "pass") is True
    if fmt != "txt":
        for rid, r in rescan.items():
            if rid.startswith("formatting.") and rid != "formatting.page_count":
                assert r.status == "pass", (which, fmt, rid, r.message)
    if fmt == "pdf":  # the estimate must never undercount the real page count
        assert re_doc.page_count <= pages.estimated_after_accepted, (which, re_doc.page_count)
        assert pdf_pages(data) == re_doc.page_count
    checks = run_checks(doc, job)
    items = build_report_items(checks, d, length, pages, loc, preview,
                               lambda: render_text(d, model, job, accepted_only=False,
                                                   user_location=loc), job)  # fmt: skip
    for it in items:
        if it.status != "fixed" or it.check_id not in rescan:
            continue
        if fmt == "docx" and it.check_id == "formatting.page_count":
            continue  # DOCX page count is not measurable by the parser (Pages=1 in app.xml)
        assert rescan[it.check_id].status not in ("warn", "fail"), (which, fmt, it.check_id)


def test_items_never_hide_a_still_failing_check() -> None:
    doc, model, job, loc, res, d = _scenario("none")
    preview = render_text(d, model, job, accepted_only=True, user_location=loc)
    length, pages = refresh(res.length, res.pages, d, model, preview, "A4")
    checks = run_checks(doc, job)
    items = build_report_items(checks, d, length, pages, loc, preview, lambda: preview, job)
    listed = {i.check_id for i in items}
    bad = {c.id for c in checks if c.status in ("warn", "fail")}
    assert listed == bad
    by = {i.check_id: i for i in items}
    assert by["recruiter.word_count"].status != "fixed"
    assert by["formatting.page_count"].status != "fixed"
    assert by["searchability.contact_address"].status == "fixed"


def test_accept_everything_reaches_the_target_or_says_why_not() -> None:
    doc, model, job, loc, res, d = _scenario("all")
    preview = render_text(d, model, job, accepted_only=True, user_location=loc)
    length, pages = refresh(res.length, res.pages, d, model, preview, "A4")
    assert length is not None and pages is not None
    assert length.words_after_accepted < length.words_before
    assert pages.estimated_after_accepted < pages.estimated_before
    assert pages.is_estimate is True
    assert accept_all(d) is not None
