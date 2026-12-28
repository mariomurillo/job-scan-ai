"""Location API (plan 17a2): contract, locks, outdated, security, export, logs."""

import logging

from fastapi.testclient import TestClient
from rewrite_api_helpers import P, make_rewrite, make_scan, resume_text

from app.parsing import parse_resume

LOC = {"city": "Austin", "region": "TX", "attested": True}
NO_ADDR = resume_text().replace(" | Austin, TX", "")


def setup(c: TestClient) -> dict:  # type: ignore[type-arg]
    _, sid = make_scan(c, text=NO_ADDR)
    return make_rewrite(c, sid)


def put(c: TestClient, rid: str, body: dict | None = None):  # type: ignore[no-untyped-def,type-arg]
    return c.put(f"{P}/rewrites/{rid}/location", json=body or LOC)


def test_put_valid_and_delete(rw: TestClient) -> None:
    out = setup(rw)
    rid = out["id"]
    assert out["user_location"] is None and out["location_needed"] is True
    assert "Colombia" in out["location_options"]
    r = put(rw, rid)
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["user_location"]["city"] == "Austin" and b["location_needed"] is False
    ch = next(c for c in b["changes"] if c["id"] == "c_location")
    assert ch["decision"] == "accepted" and ch["op"] == "user_contact"
    assert "Austin, TX" in b["preview_text"]
    assert b["estimate"]["after_accepted"] == out["estimate"]["after_accepted"]
    d = rw.delete(f"{P}/rewrites/{rid}/location")
    assert d.status_code == 200
    assert d.json()["items"] == out["items"] and d.json()["changes"] == out["changes"]
    assert d.json()["location_needed"] is True
    assert rw.delete(f"{P}/rewrites/{rid}/location").status_code == 404


def test_put_twice_replaces_and_keeps_decisions(rw: TestClient) -> None:
    rid = setup(rw)["id"]
    cid = next(
        c["id"]
        for c in rw.get(f"{P}/rewrites/{rid}").json()["changes"]
        if c["decision"] == "pending"
    )
    rw.patch(
        f"{P}/rewrites/{rid}", json={"decisions": [{"change_id": cid, "decision": "accepted"}]}
    )
    put(rw, rid)
    b = put(rw, rid, {"city": "Bogota", "region": "Colombia", "attested": True}).json()
    assert [i["text"] for i in b["items"] if i["op"] == "user_contact"] == ["Bogota, Colombia"]
    assert next(c for c in b["changes"] if c["id"] == cid)["decision"] == "accepted"
    assert "Austin" not in b["preview_text"]


def test_validation_codes_and_no_echo(rw: TestClient) -> None:
    rid = setup(rw)["id"]
    cases = [({**LOC, "attested": False}, "location_not_attested"),
             ({**LOC, "city": "Calle 5"}, "location_format"),
             ({**LOC, "region": "Narnia"}, "location_format"),
             ({**LOC, "city": "Http"}, "location_not_allowed")]  # fmt: skip
    for body, code in cases:
        r = put(rw, rid, body)
        assert r.status_code == 422 and r.json()["error"]["code"] == code, r.text
        assert "Calle" not in r.text and "Http" not in r.text and "Narnia" not in r.text
    r = put(rw, rid, {**LOC, "extra": 1})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    assert put(rw, rid, {"city": 5, "region": "TX", "attested": True}).status_code == 422


def test_resume_with_address_is_409(rw: TestClient) -> None:
    _, sid = make_scan(rw)
    out = make_rewrite(rw, sid)
    assert out["location_needed"] is False
    r = put(rw, out["id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "location_not_needed"


def test_locked_and_outdated(rw: TestClient) -> None:
    from app.db.models import Rewrite

    rid = setup(rw)["id"]
    with rw.app.state.session_factory() as db:  # type: ignore[attr-defined]
        row = db.get(Rewrite, rid)
        row.engine_version = "old"
        db.commit()
    r = put(rw, rid)
    assert r.status_code == 409 and r.json()["error"]["code"] == "rewrite_outdated"
    with rw.app.state.session_factory() as db:  # type: ignore[attr-defined]
        row = db.get(Rewrite, rid)
        row.status = "applied"
        db.commit()
    for r in (put(rw, rid), rw.delete(f"{P}/rewrites/{rid}/location")):
        assert r.status_code == 409 and r.json()["error"]["code"] == "rewrite_locked"


def test_security(rw: TestClient) -> None:
    rid = setup(rw)["id"]
    bad = {"Origin": "http://evil.example"}
    assert rw.put(f"{P}/rewrites/{rid}/location", json=LOC, headers=bad).status_code == 403
    assert rw.delete(f"{P}/rewrites/{rid}/location", headers=bad).status_code == 403
    remote = TestClient(rw.app, base_url="http://localhost", client=("203.0.113.9", 5000))
    r = remote.put(f"{P}/rewrites/{rid}/location", json=LOC)
    assert r.status_code == 403 and r.json()["error"]["code"] == "non_local_client"
    host = TestClient(rw.app, base_url="http://testserver")
    assert host.put(f"{P}/rewrites/{rid}/location", json=LOC).status_code == 403
    assert rw.put(f"{P}/rewrites/nope/location", json=LOC).status_code == 404


def test_tampered_draft_json_never_exports(rw: TestClient) -> None:
    from app.db.models import Rewrite
    from app.schemas import ResumeDraft

    rid = setup(rw)["id"]
    rw.patch(f"{P}/rewrites/{rid}", json={"accept_all": True})
    with rw.app.state.session_factory() as db:  # type: ignore[attr-defined]
        row = db.get(Rewrite, rid)
        d = ResumeDraft.model_validate_json(row.draft_json)
        it = d.items[1].model_copy(update={"id": "d999", "text": "123 Main St", "role": "contact",
                                           "op": "user_contact", "origin": "user", "sources": [],
                                           "decision": "accepted"})  # fmt: skip
        d.items.insert(2, it)
        row.draft_json = d.model_dump_json()
        db.commit()
    got = rw.get(f"{P}/rewrites/{rid}")
    assert got.status_code == 200 and "123 Main" not in got.json()["preview_text"]
    for fmt in ("txt", "docx"):
        r = rw.post(f"{P}/rewrites/{rid}/export?format={fmt}", json={})
        assert r.status_code in (200, 422) and b"123 Main" not in r.content


def test_export_roundtrip_and_logs(rw: TestClient, caplog) -> None:  # type: ignore[no-untyped-def]
    caplog.set_level(logging.DEBUG)
    rid = setup(rw)["id"]
    rw.patch(f"{P}/rewrites/{rid}", json={"accept_all": True})
    no = rw.post(f"{P}/rewrites/{rid}/export?format=docx", json={})
    assert parse_resume(no.content, "a.docx", None).contact.has_address is False
    put(rw, rid)
    for fmt, ext in (("docx", "a.docx"), ("txt", None), ("md", None)):
        r = rw.post(f"{P}/rewrites/{rid}/export?format={fmt}", json={})
        assert r.status_code == 200, r.text
        if fmt == "docx":
            assert parse_resume(r.content, ext, None).contact.has_address is True
        else:
            assert "Austin, TX" in r.text
            assert parse_resume(None, None, r.text).contact.has_address is True
    msgs = " ".join(rec.getMessage() for rec in caplog.records)
    assert "Austin" not in msgs and "event=location_set" in msgs
