"""Whole flow through the API on the synthetic corpus: create, review, export, apply (plan 16g)."""

import sys
from pathlib import Path

import pytest
from flow_helpers import P, create, decide, export, make_client, scan_case

sys.path.insert(0, str(Path(__file__).parents[1] / "rewrite"))
from corpus import CASES  # noqa: E402

OK = [c for c in CASES if not c.blocked]
BLOCKED = [c for c in CASES if c.blocked]


@pytest.mark.parametrize("case", OK, ids=[c.id for c in OK])
def test_flow_to_applied_child_scan(case, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    c = make_client(tmp_path)
    sid = scan_case(c, case)
    rw = create(c, sid)
    assert rw["status"] == "draft" and rw["engine"] == "deterministic"
    assert export(c, rw["id"], "docx").status_code in (200, 409)
    rw = decide(c, rw["id"], accept_all=True)
    assert all(ch["decision"] == "accepted" for ch in rw["changes"])
    for fmt in ("docx", "txt", "md"):
        r = export(c, rw["id"], fmt)
        assert r.status_code == 200, (fmt, r.text)
        assert r.headers["cache-control"] == "no-store"
    out = c.post(f"{P}/rewrites/{rw['id']}/apply")
    assert out.status_code == 201, out.text
    child = c.get(f"{P}/scans/{out.json()['scan_id']}").json()
    assert child["parent_scan_id"] == sid
    again = c.post(f"{P}/rewrites/{rw['id']}/apply")  # idempotent
    assert again.status_code == 201 and again.json() == out.json()


@pytest.mark.parametrize("case", BLOCKED, ids=[c.id for c in BLOCKED])
def test_blocked_resume_is_refused_cleanly(case, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    c = make_client(tmp_path)
    sid = scan_case(c, case)
    el = c.get(f"{P}/scans/{sid}/rewrite/eligibility").json()
    assert el["eligible"] is False
    assert case.blocked in [b["code"] for b in el["trust"]["blockers"]]
    r = c.post(f"{P}/scans/{sid}/rewrite", json={})
    assert r.status_code == 422 and r.json()["error"]["code"] == "rewrite_not_trustworthy"
    assert case.blocked in r.json()["error"]["details"]["blockers"]
