"""Edge paths of the rewrite API: apply retry, estimate drift, conflicts, fact_rejected (16g)."""

import sys
from pathlib import Path

import pytest
from flow_helpers import P, create, decide, make_client, scan_case

sys.path.insert(0, str(Path(__file__).parents[1] / "rewrite"))
from corpus import CASES  # noqa: E402

from app.db.models import Rewrite, Scan  # noqa: E402
from app.errors import AppError  # noqa: E402
from app.services import rewrite_apply, rewrite_service  # noqa: E402

CASE = CASES[0]
DUP = CASE.text.replace("Tools: Docker,", "Tools: Python, SQL, Docker,")  # type: ignore[union-attr]


def _children(c, sid: str) -> int:  # type: ignore[no-untyped-def]
    with c.app.state.session_factory() as db:
        return db.query(Scan).filter(Scan.parent_scan_id == sid).count()


def test_apply_retry_after_partial_failure_reuses_resume_and_scan(tmp_path: Path) -> None:
    c = make_client(tmp_path)
    sid = scan_case(c, CASE)
    rw = decide(c, create(c, sid)["id"], accept_all=True)
    first = c.post(f"{P}/rewrites/{rw['id']}/apply").json()
    with c.app.state.session_factory() as db:  # the crash happened before the row was marked
        row = db.get(Rewrite, rw["id"])
        row.status, row.applied_scan_id, row.applied_resume_id = "draft", None, None
        db.commit()
    second = c.post(f"{P}/rewrites/{rw['id']}/apply")
    assert second.status_code == 201
    assert second.json()["scan_id"] == first["scan_id"]
    assert second.json()["resume_id"] == first["resume_id"]
    assert _children(c, sid) == 1


def test_estimate_drift_warning_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rewrite_apply, "DRIFT", -1)  # any difference counts as drift
    c = make_client(tmp_path)
    sid = scan_case(c, CASE)
    rw = decide(c, create(c, sid)["id"], accept_all=True)
    out = c.post(f"{P}/rewrites/{rw['id']}/apply").json()
    assert "estimate_drift" in c.get(f"{P}/scans/{out['scan_id']}").json()["warnings"]


def test_rejecting_a_duplicate_drop_is_a_clear_conflict_not_a_500(tmp_path: Path) -> None:
    c = make_client(tmp_path)
    from corpus import Case

    sid = scan_case(c, Case("dup", None, DUP, None, CASE.jd))
    rw = create(c, sid)
    drops = [ch for ch in rw["changes"] if ch["op"] == "drop"]
    assert drops
    r = c.patch(f"{P}/rewrites/{rw['id']}", json={"decisions": [
        {"change_id": drops[0]["id"], "decision": "rejected"}]})  # fmt: skip
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "decision_conflict" and "duplicate_skill" in err["details"]["violations"]
    again = c.get(f"{P}/rewrites/{rw['id']}")  # unchanged and still usable
    assert again.status_code == 200 and again.json()["changes"] == rw["changes"]
    assert c.patch(f"{P}/rewrites/{rw['id']}", json={"reject_all": True}).status_code == 200


def test_format_normalisation_can_be_rejected(tmp_path: Path) -> None:
    c = make_client(tmp_path)
    case = next(x for x in CASES if x.id == "junior_docx_table")
    sid = scan_case(c, case)
    rw = create(c, sid)
    fmt = [ch for ch in rw["changes"] if ch["op"] == "normalize_format"]
    assert fmt, "a table layout must produce a normalize_format change"
    for ch in fmt:
        r = c.patch(f"{P}/rewrites/{rw['id']}", json={"decisions": [
            {"change_id": ch["id"], "decision": "rejected"}]})  # fmt: skip
        assert r.status_code in (200, 422), r.text
        assert r.status_code != 422 or r.json()["error"]["code"] == "decision_conflict"


def test_fact_rejected_when_regeneration_fails_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = make_client(tmp_path)
    sid = scan_case(c, CASE)
    rw = create(c, sid)
    gap = rw["gaps"][0]["canonical"]
    real = rewrite_service.prepare_rebuild

    def boom(*a, **k):  # type: ignore[no-untyped-def]
        raise AppError("rewrite_failed_verification", "x", 422)

    monkeypatch.setattr(rewrite_service, "prepare_rebuild", boom)
    r = c.post(f"{P}/rewrites/{rw['id']}/facts",
               json={"canonical": gap, "target": "skills", "entry_ids": ["e1"],
                     "attested": True})  # fmt: skip
    assert r.status_code == 422 and r.json()["error"]["code"] == "fact_rejected"
    monkeypatch.setattr(rewrite_service, "prepare_rebuild", real)
    assert c.get(f"{P}/rewrites/{rw['id']}").json()["user_facts"] == []


def test_rewrite_rate_limit_is_configurable(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app

    c = TestClient(
        create_app(Settings(data_dir=tmp_path / "d", rewrite_rate_limit=2)),
        base_url="http://localhost",
    )
    sid = scan_case(c, CASE)
    codes = [c.post(f"{P}/scans/{sid}/rewrite", json={}).status_code for _ in range(3)]
    assert codes == [201, 201, 429]


def test_apply_again_after_the_child_scan_was_deleted_is_a_clear_409(tmp_path: Path) -> None:
    c = make_client(tmp_path)
    sid = scan_case(c, CASE)
    rw = decide(c, create(c, sid)["id"], accept_all=True)
    out = c.post(f"{P}/rewrites/{rw['id']}/apply").json()
    assert c.delete(f"{P}/scans/{out['scan_id']}").status_code == 204
    r = c.post(f"{P}/rewrites/{rw['id']}/apply")
    assert r.status_code == 409 and r.json()["error"]["code"] == "rewrite_locked"
