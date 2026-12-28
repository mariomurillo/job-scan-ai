"""User facts: persistence, migration, copy rules, no leaks (plan 16c2)."""
# ruff: noqa: E501

import logging
import sqlite3
from pathlib import Path

from fact_api_helpers import JOB_GAPS, STMT, add, bullet, setup, skills
from fastapi.testclient import TestClient
from rewrite_api_helpers import P, make_scan, resume_text
from sqlalchemy import create_engine

from app.db.session import init_db


def test_facts_survive_reload(rw: TestClient) -> None:
    _, out = setup(rw)
    add(rw, out["id"], bullet())
    again = rw.get(f"{P}/rewrites/{out['id']}").json()
    assert [f["id"] for f in again["user_facts"]] == ["u1"] and STMT in again["preview_text"]
    lst = rw.get(f"{P}/rewrites/{out['id']}/facts").json()["items"]
    assert lst[0]["statement"] == STMT and lst[0]["created_at"]


def test_migration_adds_column_to_old_schema(tmp_path: Path) -> None:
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
    init_db(engine)  # idempotent
    with engine.connect() as c:
        cols = {r[1] for r in c.exec_driver_sql("PRAGMA table_info(rewrites)")}
        val = c.exec_driver_sql("SELECT user_facts_json FROM rewrites").scalar()
    assert "user_facts_json" in cols and val == "[]"


def test_copy_from_other_resume_and_dropped_facts(rw: TestClient) -> None:
    sid, out = setup(rw)
    add(rw, out["id"], bullet())
    add(rw, out["id"], skills())
    _, sid2 = make_scan(rw, text=resume_text(5), job=JOB_GAPS)
    r = rw.post(f"{P}/scans/{sid2}/rewrite", json={"copy_facts_from": out["id"]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "fact_source_mismatch"
    # a job that no longer asks for terraform drops that fact, keeps none invalid
    s3 = rw.post(
        f"{P}/scans",
        json={
            "resume_id": out["scan_id"] and rw.get(f"{P}/scans/{sid}").json()["resume_id"],
            "job_text": JOB_GAPS.replace("Terraform", "Ansible"),
        },
    )
    r = rw.post(f"{P}/scans/{s3.json()['id']}/rewrite", json={"copy_facts_from": out["id"]})
    assert r.status_code == 201
    assert r.json()["warnings"].count("fact_dropped") == 1
    assert [f["canonical"] for f in r.json()["user_facts"]] == ["aws"]


def test_statements_not_in_logs_or_errors(rw: TestClient, caplog) -> None:  # type: ignore[no-untyped-def]
    caplog.set_level(logging.DEBUG)
    _, out = setup(rw)
    secret = "Provisioned Terraform estate for the Zq platform team."
    r = add(rw, out["id"], bullet(statement=secret))
    assert r.status_code == 422 and secret not in r.text  # message never echoes the text
    ok = "Provisioned Terraform estate for the platform team every sprint."
    assert add(rw, out["id"], bullet(statement=ok)).status_code == 201
    rw.delete(f"{P}/rewrites/{out['id']}/facts/u1")
    logs = "\n".join(r.getMessage() for r in caplog.records)
    assert "Provisioned" not in logs and "fact_id=u1" not in logs
    assert "event=fact_deleted" in logs


def _src_with(rw: TestClient, facts: list[dict]) -> tuple[str, str, str]:  # type: ignore[type-arg]
    import json

    from test_rewrite_facts_limit import set_row

    sid, out = setup(rw)
    add(rw, out["id"], bullet())
    add(rw, out["id"], skills())
    stored = rw.get(f"{P}/rewrites/{out['id']}/facts").json()["items"]
    set_row(rw, out["id"], user_facts_json=json.dumps([*stored, *facts]))
    return sid, out["id"], rw.get(f"{P}/scans/{sid}").json()["resume_id"]


def test_copy_keeps_valid_with_fingerprints_and_drops_legacy_and_duplicates(rw: TestClient) -> None:
    legacy = {"id": "u8", "created_at": "t", "canonical": "git", "target": "skills", "attested": True,
              "entry_id": None}  # fmt: skip
    dup = {"id": "u9", "created_at": "t", "canonical": "aws", "target": "skills", "attested": True,
           "entry_ids": ["e1"], "entry_fps": ["x"], "display": "AWS"}  # fmt: skip
    sid, rid, resume_id = _src_with(rw, [legacy, dup])
    s2 = rw.post(f"{P}/scans", json={"resume_id": resume_id, "job_text": JOB_GAPS})
    r = rw.post(f"{P}/scans/{s2.json()['id']}/rewrite", json={"copy_facts_from": rid})
    assert r.status_code == 201, r.text
    got = r.json()
    assert sorted(f["canonical"] for f in got["user_facts"]) == ["aws", "terraform"]
    assert got["warnings"].count("fact_dropped") == 2
    assert all("entry_fps" not in f and f["display"] for f in got["user_facts"])
    assert STMT in got["preview_text"]
