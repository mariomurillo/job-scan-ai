"""Per-draft user-facts limit: default, raise/lower, copy, migration, security."""

import json
import sqlite3
from pathlib import Path

import pytest
from fact_api_helpers import add, bullet, setup, skills
from fastapi.testclient import TestClient
from rewrite_api_helpers import P
from sqlalchemy import create_engine

from app.db.models import Rewrite
from app.db.session import init_db


def put(c: TestClient, rid: str, body: object, **kw: object):  # type: ignore[no-untyped-def]
    return c.patch(f"{P}/rewrites/{rid}/facts/limit", json=body, **kw)


def set_row(c: TestClient, rid: str, **vals: object) -> None:
    with c.app.state.session_factory() as db:  # type: ignore[attr-defined]
        row = db.get(Rewrite, rid)
        for k, v in vals.items():
            setattr(row, k, v)
        db.commit()


def test_default_is_ten_and_unchanged(rw: TestClient) -> None:
    _, out = setup(rw)
    assert out["facts_limit"] == {"current": 10, "default": 10, "hard_max": 50}
    assert rw.get(f"{P}/rewrites/{out['id']}").json()["facts_limit"]["current"] == 10


def test_raise_keeps_draft_identical(rw: TestClient) -> None:
    _, out = setup(rw)
    r = put(rw, out["id"], {"max_facts": 25})
    assert r.status_code == 200 and r.json()["facts_limit"]["current"] == 25
    new = r.json()
    for k in ("items", "changes", "gaps", "estimate", "preview_text", "engine"):
        assert new[k] == out[k]
    assert rw.get(f"{P}/rewrites/{out['id']}").json()["facts_limit"]["current"] == 25


@pytest.mark.parametrize("n", [9, 0, -1, 51, 1000])
def test_out_of_range(rw: TestClient, n: int) -> None:
    _, out = setup(rw)
    r = put(rw, out["id"], {"max_facts": n})
    assert r.status_code == 422 and r.json()["error"]["code"] == "fact_limit_out_of_range"
    assert rw.get(f"{P}/rewrites/{out['id']}").json()["facts_limit"]["current"] == 10


def test_bad_body_and_unknown_rewrite(rw: TestClient) -> None:
    _, out = setup(rw)
    assert put(rw, out["id"], {"max_facts": 20, "x": 1}).status_code == 422
    assert put(rw, out["id"], {"max_facts": "a"}).status_code == 422
    assert put(rw, out["id"], {}).status_code == 422
    assert put(rw, "nope", {"max_facts": 20}).status_code == 404


def test_lower_below_count_and_lower_ok(rw: TestClient) -> None:
    _, out = setup(rw)
    rid = out["id"]
    put(rw, rid, {"max_facts": 30})
    facts = [
        {"id": f"u{i}", "created_at": "t", "canonical": "aws", "target": "skills", "attested": True}
        for i in range(12)
    ]
    set_row(rw, rid, user_facts_json=json.dumps(facts))
    # facts in the row are only counted by this check; no engine run happens
    r = put(rw, rid, {"max_facts": 11})
    assert r.status_code == 422 and r.json()["error"]["code"] == "fact_limit_below_count"
    assert r.json()["error"]["details"]["current"] == 30
    set_row(rw, rid, user_facts_json="[]")
    r = put(rw, rid, {"max_facts": 10})
    assert r.status_code == 200 and r.json()["facts_limit"]["current"] == 10


def test_add_uses_draft_limit_and_message(rw: TestClient) -> None:
    _, out = setup(rw)
    rid = out["id"]
    set_row(rw, rid, max_facts=1)  # below the public minimum, only to exercise the check
    assert add(rw, rid, skills()).status_code == 201
    r = add(rw, rid, bullet())
    err = r.json()["error"]
    assert r.status_code == 422 and err["code"] == "fact_limit"
    assert err["message"] == "You reached the limit of 1 facts for this draft."
    assert err["details"] == {"current": 1, "hard_max": 50}
    set_row(rw, rid, max_facts=2)
    assert add(rw, rid, bullet()).status_code == 201


def test_copy_facts_carries_limit(rw: TestClient) -> None:
    sid, out = setup(rw)
    rid = out["id"]
    put(rw, rid, {"max_facts": 33})
    add(rw, rid, skills())
    other = rw.post(f"{P}/scans/{sid}/rewrite", json={"copy_facts_from": rid}).json()
    assert other["facts_limit"]["current"] == 33
    set_row(rw, rid, max_facts=500)  # corrupt value is bounded by the hard max
    third = rw.post(f"{P}/scans/{sid}/rewrite", json={"copy_facts_from": rid}).json()
    assert third["facts_limit"]["current"] == 50
    plain = rw.post(f"{P}/scans/{sid}/rewrite", json={}).json()
    assert plain["facts_limit"]["current"] == 10


def test_applied_draft_is_locked(rw: TestClient) -> None:
    _, out = setup(rw)
    rid = out["id"]
    rw.patch(f"{P}/rewrites/{rid}", json={"accept_all": True})
    assert rw.post(f"{P}/rewrites/{rid}/apply", json={}).status_code == 201
    r = put(rw, rid, {"max_facts": 20})
    assert r.status_code == 409 and r.json()["error"]["code"] == "rewrite_locked"


def test_security_dependencies(rw: TestClient) -> None:
    _, out = setup(rw)
    rid = out["id"]
    body = {"max_facts": 20}
    bad = TestClient(rw.app, base_url="http://testserver")
    assert put(bad, rid, body).status_code == 403
    remote = TestClient(rw.app, base_url="http://localhost", client=("203.0.113.9", 5000))
    assert put(remote, rid, body).status_code == 403
    assert put(rw, rid, body, headers={"Origin": "http://evil.example"}).status_code == 403
    assert rw.get(f"{P}/rewrites/{rid}").json()["facts_limit"]["current"] == 10


def test_migration_adds_max_facts(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute(
        "CREATE TABLE rewrites (id TEXT PRIMARY KEY, scan_id TEXT, resume_id TEXT, "
        "created_at TEXT, updated_at TEXT, status TEXT, engine TEXT, engine_version TEXT, "
        "taxonomy_version TEXT, source_sha256 TEXT, model_json TEXT, draft_json TEXT, "
        "options_json TEXT, estimate_json TEXT, applied_scan_id TEXT, applied_resume_id TEXT)"
    )
    con.execute("INSERT INTO rewrites (id) VALUES ('old')")
    con.commit()
    con.close()
    engine = create_engine(f"sqlite:///{path}")
    init_db(engine)
    init_db(engine)
    with engine.connect() as c:
        cols = {r[1] for r in c.exec_driver_sql("PRAGMA table_info(rewrites)")}
        val = c.exec_driver_sql("SELECT max_facts FROM rewrites").scalar()
    assert "max_facts" in cols and val == 10
