"""User facts API (plan 16c2): contract, id stability, locks, security, export."""
# ruff: noqa: E501

import io

import docx
import pytest
from fact_api_helpers import STMT, add, bullet, setup, skills
from fastapi.testclient import TestClient
from rewrite_api_helpers import P


def test_add_list_delete_roundtrip(rw: TestClient) -> None:
    _, out = setup(rw)
    rid = out["id"]
    assert out["user_facts"] == [] and "after_resume_only" in out["estimate"]
    r = add(rw, rid, bullet())
    assert r.status_code == 201, r.text
    body = r.json()
    f = body["user_facts"][0]
    assert f["id"] == "u1" and f["canonical"] == "terraform" and f["has_number"] is False
    it = next(i for i in body["items"] if i["op"] == "user_fact")
    assert it["origin"] == "user" and it["text"] == STMT and it["decision"] == "accepted"
    assert STMT in body["preview_text"]
    assert rw.get(f"{P}/rewrites/{rid}/facts").json()["items"][0]["id"] == "u1"
    assert "terraform" not in [g["canonical"] for g in body["gaps"]]
    d = rw.delete(f"{P}/rewrites/{rid}/facts/u1")
    assert d.status_code == 200 and d.json()["user_facts"] == []
    assert d.json()["items"] == out["items"] and d.json()["estimate"] == out["estimate"]
    assert rw.delete(f"{P}/rewrites/{rid}/facts/u1").status_code == 404


def test_preflight_is_read_only_and_rejected_conflict_is_predictable(rw: TestClient) -> None:
    from app.errors import AppError
    from app.schemas import UserFactIn
    from app.services import rewrite_store as store
    from app.services.rewrite_facts import prepare_fact_insertion

    _, out = setup(rw)
    rid = out["id"]
    db = rw.app.state.session_factory()
    try:
        row = store.get_row(db, rid)
        before = (row.draft_json, row.user_facts_json, row.updated_at)
        prepared = prepare_fact_insertion(
            db, rw.app.state.settings, rid, UserFactIn.model_validate(bullet())
        )
        assert prepared.draft_revision
        assert prepared.fact.id == "u1"
        assert any(i.user_fact_id == "u1" for i in prepared.out.items)
        assert (row.draft_json, row.user_facts_json, row.updated_at) == before
        stale = {**bullet(), "expected_revision": "stale"}
        assert add(rw, rid, stale).json()["error"]["code"] == "rewrite_outdated"
    finally:
        db.close()

    conflict = {
        "canonical": "communication",
        "target": "bullet",
        "entry_ids": ["e1"],
        "statement": "Demonstrated communication skills by communicating with stakeholders "
        "and members of my team and other teams to implement requirements from the business.",
        "attested": True,
    }
    db = rw.app.state.session_factory()
    try:
        row = store.get_row(db, rid)
        with pytest.raises(AppError) as err:
            prepare_fact_insertion(
                db, rw.app.state.settings, rid, UserFactIn.model_validate(conflict)
            )
        assert err.value.code == "fact_rejected"
        assert (row.draft_json, row.user_facts_json, row.updated_at) == before
    finally:
        db.close()


def test_decisions_preserved_and_estimate_restored(rw: TestClient) -> None:
    _, out = setup(rw)
    rid = out["id"]
    cid = next(c["id"] for c in out["changes"] if c["decision"] == "pending")
    p = rw.patch(
        f"{P}/rewrites/{rid}", json={"decisions": [{"change_id": cid, "decision": "accepted"}]}
    )
    before = p.json()
    body = add(rw, rid, skills()).json()
    assert next(c for c in body["changes"] if c["id"] == cid)["decision"] == "accepted"
    assert body["estimate"]["after_resume_only"] == before["estimate"]["after_accepted"]
    back = rw.delete(f"{P}/rewrites/{rid}/facts/u1").json()
    assert back["estimate"]["after_accepted"] == before["estimate"]["after_accepted"]
    assert next(c for c in back["changes"] if c["id"] == cid)["decision"] == "accepted"
    again = add(rw, rid, skills()).json()
    uc = next(c for c in again["changes"] if c["op"] == "user_fact")
    rej = rw.patch(
        f"{P}/rewrites/{rid}", json={"decisions": [{"change_id": uc["id"], "decision": "rejected"}]}
    )
    assert (
        STMT not in rej.json()["preview_text"] and "AWS" not in rej.json()["preview_text"].split()
    )
    reg = rw.post(f"{P}/rewrites/{rid}/regenerate", json={}).json()
    assert next(c for c in reg["changes"] if c["op"] == "user_fact")["decision"] == "rejected"


def test_errors_use_envelope_and_do_not_change_draft(rw: TestClient) -> None:
    _, out = setup(rw)
    rid = out["id"]
    cases = [
        (bullet(attested=False), 422, "fact_not_attested"),
        (bullet(entry="e99"), 404, "entry_not_found"),
        (bullet(statement="Provisioned Terraform infrastructure back in 2021 for the team."),
         422, "fact_not_allowed"),
        ({"canonical": "terraform", "target": "bullet", "extra": 1}, 422, "validation_error"),
    ]  # fmt: skip
    for body, status, code in cases:
        r = add(rw, rid, body)
        assert r.status_code == status and r.json()["error"]["code"] == code, r.text
    assert rw.get(f"{P}/rewrites/{rid}").json()["items"] == out["items"]
    assert add(rw, rid, skills()).status_code == 201
    r = add(rw, rid, skills())
    assert r.status_code == 409 and r.json()["error"]["code"] == "fact_duplicate"
    assert add(rw, "nope", skills()).status_code == 404


def test_limit_and_locked_and_copy(rw: TestClient) -> None:
    sid, out = setup(rw)
    rid = out["id"]
    assert add(rw, rid, skills()).status_code == 201
    other = rw.post(f"{P}/scans/{sid}/rewrite", json={"copy_facts_from": rid}).json()
    assert [f["canonical"] for f in other["user_facts"]] == ["aws"] and other["warnings"] == []
    gone = rw.post(f"{P}/scans/{sid}/rewrite", json={"copy_facts_from": "missing"})
    assert gone.status_code == 404
    rw.patch(f"{P}/rewrites/{rid}", json={"accept_all": True})
    assert rw.post(f"{P}/rewrites/{rid}/apply", json={}).status_code == 201
    r = add(rw, rid, skills("terraform"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "rewrite_locked"
    assert rw.delete(f"{P}/rewrites/{rid}/facts/u1").json()["error"]["code"] == "rewrite_locked"


def test_security_dependencies(rw: TestClient) -> None:
    _, out = setup(rw)
    rid = out["id"]
    bad = TestClient(rw.app, base_url="http://testserver")
    assert bad.get(f"{P}/rewrites/{rid}/facts").status_code == 403
    remote = TestClient(rw.app, base_url="http://localhost", client=("203.0.113.9", 5000))
    assert remote.post(f"{P}/rewrites/{rid}/facts", json=skills()).status_code == 403
    assert remote.delete(f"{P}/rewrites/{rid}/facts/u1").status_code == 403
    evil = {"Origin": "http://evil.example"}
    assert rw.post(f"{P}/rewrites/{rid}/facts", json=skills(), headers=evil).status_code == 403
    assert rw.delete(f"{P}/rewrites/{rid}/facts/u1", headers=evil).status_code == 403


def test_export_and_apply_include_facts_unlabelled(rw: TestClient) -> None:
    _, out = setup(rw)
    rid = out["id"]
    add(rw, rid, bullet())
    add(rw, rid, skills())
    rw.patch(f"{P}/rewrites/{rid}", json={"accept_all": True})
    txt = rw.post(f"{P}/rewrites/{rid}/export?format=txt", json={})
    assert txt.status_code == 200 and STMT in txt.text and "AWS" in txt.text
    assert "added by you" not in txt.text.lower()
    dx = rw.post(f"{P}/rewrites/{rid}/export?format=docx", json={})
    paras = [p.text for p in docx.Document(io.BytesIO(dx.content)).paragraphs]
    assert any(STMT in p for p in paras)
    ap = rw.post(f"{P}/rewrites/{rid}/apply", json={})
    assert ap.status_code == 201


def test_gap_fact_eligible_flag(rw: TestClient) -> None:
    from app.nlp.taxonomy import load_taxonomy

    _, out = setup(rw)
    rid = out["id"]
    skills_ = load_taxonomy().skills
    assert out["gaps"] and all("fact_eligible" in g for g in out["gaps"])
    for g in out["gaps"]:
        assert g["fact_eligible"] == (g["canonical"] in skills_), g
    assert any(g["canonical"] == "terraform" and g["fact_eligible"] for g in out["gaps"])
    non = [g for g in out["gaps"] if not g["fact_eligible"]]
    for g in non:
        r = add(rw, rid, {**skills(g["canonical"])})
        assert r.status_code == 422 and r.json()["error"]["code"] == "fact_unknown_skill"
    # an eligible gap still works end to end
    assert add(rw, rid, bullet()).status_code == 201
    assert add(rw, rid, skills("aws")).status_code == 201
    r = add(rw, rid, skills("aws"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "fact_duplicate"
