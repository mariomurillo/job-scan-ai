from fastapi.testclient import TestClient
from rewrite_api_helpers import JOB, P, make_rewrite, make_scan, resume_text


def test_full_flow_and_lineage(rw: TestClient) -> None:
    _, sid = make_scan(rw)
    out = make_rewrite(rw, sid)
    assert out["status"] == "draft" and out["engine"] == "deterministic"
    assert out["source"]["spans"] and out["implications_version"]
    assert rw.get(f"{P}/scans/{sid}/rewrite/eligibility").json()["eligible"] is True
    assert rw.get(f"{P}/scans/{sid}/rewrites").json()["items"][0]["id"] == out["id"]
    p = rw.patch(f"{P}/rewrites/{out['id']}", json={"accept_all": True})
    assert p.status_code == 200
    assert all(c["decision"] == "accepted" for c in p.json()["changes"])
    a = rw.post(f"{P}/rewrites/{out['id']}/apply", json={})
    assert a.status_code == 201, a.text
    new = a.json()
    lin = rw.get(f"{P}/scans/{new['scan_id']}/lineage").json()
    ids = [x["id"] for x in lin["items"]]
    assert ids == [sid, new["scan_id"]]
    again = rw.post(f"{P}/rewrites/{out['id']}/apply", json={})
    assert again.json()["scan_id"] == new["scan_id"]
    assert rw.patch(f"{P}/rewrites/{out['id']}", json={"accept_all": True}).status_code == 409
    got = rw.get(f"{P}/rewrites/{out['id']}").json()
    assert got["status"] == "applied" and got["applied_scan_id"] == new["scan_id"]


def test_apply_with_pending_is_409(rw: TestClient) -> None:
    _, sid = make_scan(rw)
    out = make_rewrite(rw, sid)
    assert any(c["decision"] == "pending" for c in out["changes"])
    r = rw.post(f"{P}/rewrites/{out['id']}/apply", json={})
    assert r.status_code == 409 and r.json()["error"]["code"] == "review_incomplete"


def test_reject_reorder_restores_source_order(rw: TestClient) -> None:
    _, sid = make_scan(rw)
    out = make_rewrite(rw, sid)
    reorders = [c for c in out["changes"] if c["op"] == "reorder"]
    if not reorders:
        return
    p = rw.patch(
        f"{P}/rewrites/{out['id']}",
        json={"decisions": [{"change_id": c["id"], "decision": "rejected"} for c in reorders]},
    )
    assert p.status_code == 200, p.text
    starts = {s["id"]: s["start"] for s in p.json()["source"]["spans"]}
    bullets = [i for i in p.json()["items"] if i["role"] == "bullet" and i["sources"]]
    by_entry: dict[str, list[int]] = {}
    for i in bullets:
        by_entry.setdefault(i["entry_id"], []).append(starts[i["sources"][0]])
    assert all(v == sorted(v) for v in by_entry.values())


def test_unknown_change_and_bad_body(rw: TestClient) -> None:
    _, sid = make_scan(rw)
    out = make_rewrite(rw, sid)
    r = rw.patch(
        f"{P}/rewrites/{out['id']}",
        json={"decisions": [{"change_id": "zz", "decision": "accepted"}]},
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "unknown_change"
    r = rw.patch(f"{P}/rewrites/{out['id']}", json={"text": "free text"})
    assert r.status_code == 422
    assert "free text" not in r.text


def test_reject_all_keeps_valid_state(rw: TestClient) -> None:
    _, sid = make_scan(rw)
    out = make_rewrite(rw, sid)
    r = rw.patch(f"{P}/rewrites/{out['id']}", json={"reject_all": True})
    assert r.status_code in (200, 422)
    if r.status_code == 422:
        assert r.json()["error"]["code"] == "decision_conflict"
        assert rw.get(f"{P}/rewrites/{out['id']}").status_code == 200


def test_delete_and_cascade(rw: TestClient) -> None:
    rid, sid = make_scan(rw)
    a = make_rewrite(rw, sid)
    b = make_rewrite(rw, sid)
    assert rw.delete(f"{P}/rewrites/{a['id']}").status_code == 204
    assert rw.get(f"{P}/rewrites/{a['id']}").status_code == 404
    assert rw.delete(f"{P}/scans/{sid}").status_code == 204
    assert rw.get(f"{P}/rewrites/{b['id']}").status_code == 404


def test_keep_five_drafts_per_scan(rw: TestClient) -> None:
    _, sid = make_scan(rw)
    first = make_rewrite(rw, sid)
    for _ in range(5):
        make_rewrite(rw, sid)
    items = rw.get(f"{P}/scans/{sid}/rewrites").json()["items"]
    assert len(items) == 5 and first["id"] not in [i["id"] for i in items]


def test_unknown_ids_404_and_llm_rejected(rw: TestClient) -> None:
    assert rw.post(f"{P}/scans/nope/rewrite", json={}).status_code == 404
    assert rw.get(f"{P}/rewrites/nope").status_code == 404
    _, sid = make_scan(rw, resume_text(4), JOB)
    r = rw.post(f"{P}/scans/{sid}/rewrite", json={"use_llm": True})
    assert r.status_code == 409 and r.json()["error"]["code"] == "llm_rewrite_unavailable"
    assert rw.get(f"{P}/scans/{sid}/rewrites").json()["items"] == []
