"""Legacy facts serve without error; logs never carry statements or labels (plan 18d)."""

import json
import logging

import pytest
from fact_api_helpers import STMT, add, bullet, setup
from fastapi.testclient import TestClient
from rewrite_api_helpers import P
from test_rewrite_facts_limit import set_row


def test_legacy_16c2_fact_serves_with_needs_entry(rw: TestClient) -> None:
    _, out = setup(rw)
    legacy = {"id": "u1", "created_at": "t", "canonical": "aws", "target": "skills",
              "attested": True, "entry_id": None}  # fmt: skip
    set_row(rw, out["id"], user_facts_json=json.dumps([legacy]))
    r = rw.get(f"{P}/rewrites/{out['id']}")
    assert r.status_code == 200, r.text
    f = r.json()["user_facts"][0]
    assert f["needs_entry"] is True and f["display"] == "aws" and "entry_fps" not in f
    assert rw.get(f"{P}/rewrites/{out['id']}/facts").status_code == 200


def test_logs_have_no_statement_or_label(rw: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    _, out = setup(rw)
    labels = [o["label"] for o in out["entry_options"]]
    r = add(rw, out["id"], bullet())
    add(rw, out["id"], bullet(entry_ids=["zz"]))
    fid = r.json()["user_facts"][0]["id"]
    rw.delete(f"{P}/rewrites/{out['id']}/facts/{fid}")
    text = "\n".join(rec.getMessage() for rec in caplog.records)
    assert STMT not in text
    assert all(lb not in text for lb in labels)
