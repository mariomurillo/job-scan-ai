"""Plan 17f: full journey over HTTP on a synthetic 3-page PDF with no address."""

import sys
from pathlib import Path

import pytest
from flow_helpers import P, create, decide, make_client

sys.path.insert(0, str(Path(__file__).parents[1] / "rewrite"))
from draft_helpers import faithful  # noqa: E402
from p17_helpers import JD, long_no_address, prepare, verify  # noqa: E402

from app.parsing import parse_resume  # noqa: E402
from app.rewrite.export.layout import build_layout  # noqa: E402
from app.rewrite.export.pdf import pdf_available, to_pdf  # noqa: E402

pytestmark = pytest.mark.skipif(not pdf_available(), reason="reportlab not installed")


def _pdf() -> bytes:
    doc, model, job = prepare(long_no_address(10, 9))
    d = verify(faithful(model), model, job, None)
    return to_pdf(build_layout(d, model), "A4", "normal")


def _check(c, sid: str, cid: str) -> dict:  # type: ignore[no-untyped-def,type-arg]
    rep = c.get(f"{P}/scans/{sid}").json()
    return next(x for x in rep["checks"] if x["id"] == cid)  # type: ignore[no-any-return]


def test_user_journey_generate_locate_accept_export_apply(tmp_path: Path) -> None:
    c = make_client(tmp_path)
    r = c.post(f"{P}/resumes", files={"file": ("cv.pdf", _pdf(), "application/pdf")})
    assert r.status_code == 201, r.text
    s = c.post(f"{P}/scans", json={"resume_id": r.json()["id"], "job_text": JD})
    sid = s.json()["id"]
    assert _check(c, sid, "searchability.contact_address")["status"] == "warn"
    assert _check(c, sid, "formatting.page_count")["status"] == "fail"
    rw = create(c, sid)
    by = {i["check_id"]: i for i in rw["report_items"]}
    assert by["searchability.contact_address"]["status"] == "needs_input"
    assert by["recruiter.word_count"]["status"] == "proposed"
    assert by["formatting.page_count"]["status"] == "proposed"
    assert rw["location_needed"] is True
    before_words = rw["length"]["words_after_accepted"]
    r = c.put(f"{P}/rewrites/{rw['id']}/location",
              json={"city": "Austin", "region": "TX", "attested": True})  # fmt: skip
    assert r.status_code == 200
    out = r.json()
    assert {i["check_id"]: i for i in out["report_items"]}[
        "searchability.contact_address"]["status"] == "fixed"  # fmt: skip
    assert "Austin, TX" in out["preview_text"]
    out = decide(c, rw["id"], accept_all=True)
    assert out["length"]["words_after_accepted"] < before_words
    assert out["pages"]["estimated_after_accepted"] < out["pages"]["estimated_before"]
    assert out["pages"]["is_estimate"] is True and out["pages"]["density"] == "compact"
    txt = c.post(f"{P}/rewrites/{rw['id']}/export", params={"format": "txt"})
    assert txt.status_code == 200 and "Austin, TX" in txt.text
    assert parse_resume(None, None, txt.text).word_count == out["length"]["words_after_accepted"]
    docx = c.post(f"{P}/rewrites/{rw['id']}/export", params={"format": "docx"})
    assert docx.status_code == 200
    done = c.post(f"{P}/rewrites/{rw['id']}/apply")
    assert done.status_code == 201
    child = done.json()["scan_id"]
    assert _check(c, child, "searchability.contact_address")["status"] == "pass"
    rep = c.get(f"{P}/scans/{child}").json()
    assert "estimate_drift" not in rep["warnings"]
    assert abs(rep["match_rate"] - out["estimate"]["after_accepted"]) <= 2
    c.app.state.engine.dispose()
