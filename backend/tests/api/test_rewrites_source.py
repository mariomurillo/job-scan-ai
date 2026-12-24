import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from rewrite_api_helpers import JOB, P, make_rewrite, make_scan, resume_text

sys.path.insert(0, str(Path(__file__).parent.parent / "parsing"))
import make_fixtures as fx  # noqa: E402

from app.db.models import Resume, Rewrite  # noqa: E402

SPANISH = (
    "Ingeniera de software con experiencia en desarrollo de sistemas y trabajo en equipo. "
    "Experiencia\nDesarrolladora, Empresa Uno, 2015 - 2020\n- Desarrollé aplicaciones para "
    "clientes de la empresa y mantuve los servicios de la organización durante varios años.\n"
) * 4


def _stale(rw: TestClient, resume_id: str) -> None:
    """Simulate a resume stored before parser fixes: no sections in parsed_json."""
    with rw.app.state.session_factory() as db:  # type: ignore[attr-defined]
        row = db.get(Resume, resume_id)
        data = json.loads(row.parsed_json)
        data["sections"] = []
        data["warnings"] = ["column_order_uncertain"]
        row.parsed_json = json.dumps(data)
        db.commit()


def test_stale_parsed_json_text_resume_is_reparsed(rw: TestClient) -> None:
    rid, sid = make_scan(rw)
    _stale(rw, rid)
    r = rw.post(f"{P}/scans/{sid}/rewrite", json={})
    assert r.status_code == 201, r.text


def test_stale_parsed_json_docx_file_is_reparsed(rw: TestClient) -> None:
    r = rw.post(f"{P}/resumes", files={"file": ("cv.docx", fx.sidebar_docx())})
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    sid = rw.post(f"{P}/scans", json={"resume_id": rid, "job_text": JOB}).json()["id"]
    _stale(rw, rid)
    out = rw.post(f"{P}/scans/{sid}/rewrite", json={})
    assert out.status_code in (201, 422)
    if out.status_code == 422:
        # a real structural verdict from the CURRENT parser, not the stale warning
        assert out.json()["error"]["code"] in (
            "rewrite_not_trustworthy",
            "rewrite_failed_verification",
        )


def test_missing_original_file_is_clear_error(rw: TestClient, tmp_path: Path) -> None:
    r = rw.post(f"{P}/resumes", files={"file": ("cv.pdf", fx.simple_pdf())})
    rid = r.json()["id"]
    sid = rw.post(f"{P}/scans", json={"resume_id": rid, "job_text": JOB}).json()["id"]
    for f in (tmp_path / "data" / "uploads").iterdir():
        f.unlink()
    out = rw.post(f"{P}/scans/{sid}/rewrite", json={})
    assert out.status_code == 409 and out.json()["error"]["code"] == "resume_source_missing"


def test_untrustworthy_resume_is_422_without_row(rw: TestClient) -> None:
    text = "Plain Person\nsome notes about nothing in particular here\n" * 12
    _, sid = make_scan(rw, text)
    r = rw.post(f"{P}/scans/{sid}/rewrite", json={})
    err = r.json()["error"]
    assert r.status_code == 422 and err["code"] == "rewrite_not_trustworthy"
    assert err["details"]["blockers"]
    assert rw.get(f"{P}/scans/{sid}/rewrite/eligibility").json()["eligible"] is False
    assert rw.get(f"{P}/scans/{sid}/rewrites").json()["items"] == []


def test_spanish_resume_unsupported_language(rw: TestClient) -> None:
    _, sid = make_scan(rw, SPANISH)
    r = rw.post(f"{P}/scans/{sid}/rewrite", json={})
    assert r.status_code == 422
    assert "unsupported_language" in r.json()["error"]["details"]["blockers"]


def test_too_long_resume(rw: TestClient) -> None:
    from app.services import rewrite_source

    base = resume_text()
    _, sid = make_scan(rw, base)
    old = rewrite_source.MAX_WORDS
    rewrite_source.MAX_WORDS = 50
    try:
        r = rw.post(f"{P}/scans/{sid}/rewrite", json={})
    finally:
        rewrite_source.MAX_WORDS = old
    assert r.status_code == 422 and r.json()["error"]["code"] == "resume_too_long_for_rewrite"


def test_outdated_implications_then_regenerate_keeps_decisions(rw: TestClient) -> None:
    _, sid = make_scan(rw)
    out = make_rewrite(rw, sid)
    first = out["changes"][0]["id"]
    rw.patch(
        f"{P}/rewrites/{out['id']}",
        json={"decisions": [{"change_id": first, "decision": "rejected"}]},
    )
    with rw.app.state.session_factory() as db:  # type: ignore[attr-defined]
        db.get(Rewrite, out["id"]).implications_version = "old"
        db.commit()
    got = rw.get(f"{P}/rewrites/{out['id']}").json()
    assert "implications_outdated" in got["warnings"]
    for call in (
        lambda: rw.patch(f"{P}/rewrites/{out['id']}", json={"accept_all": True}),
        lambda: rw.post(f"{P}/rewrites/{out['id']}/apply", json={}),
    ):
        r = call()
        assert r.status_code == 409 and r.json()["error"]["code"] == "rewrite_outdated"
    g = rw.post(f"{P}/rewrites/{out['id']}/regenerate", json={})
    assert g.status_code == 200, g.text
    body = g.json()
    assert "implications_outdated" not in body["warnings"]
    assert next(c for c in body["changes"] if c["id"] == first)["decision"] == "rejected"
    ok = rw.patch(f"{P}/rewrites/{out['id']}", json={"accept_all": True})
    assert ok.status_code == 200
    assert rw.post(f"{P}/rewrites/{out['id']}/apply", json={}).status_code == 201


def test_parser_change_is_rewrite_outdated(rw: TestClient) -> None:
    _, sid = make_scan(rw)
    out = make_rewrite(rw, sid)
    with rw.app.state.session_factory() as db:  # type: ignore[attr-defined]
        row = db.get(Rewrite, out["id"])
        m = json.loads(row.model_json)
        m["coverage"] = 0.5  # as if an older parser had produced another structure
        row.model_json = json.dumps(m)
        db.commit()
    r = rw.patch(f"{P}/rewrites/{out['id']}", json={"accept_all": True})
    assert r.status_code == 409 and r.json()["error"]["code"] == "rewrite_outdated"
