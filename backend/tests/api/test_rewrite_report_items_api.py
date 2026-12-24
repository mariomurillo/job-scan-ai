"""Plan 17d over HTTP: report_items contract, location flow, accept/reject, old drafts."""

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from rewrite_api_helpers import JOB, P, make_rewrite, make_scan, resume_text

JD = JOB + " Java."
LOC = {"city": "Austin", "region": "TX", "attested": True}
TEXT = resume_text().replace(" | Austin, TX", "")


def setup(c: TestClient, text: str = TEXT) -> dict:  # type: ignore[type-arg]
    _, sid = make_scan(c, text=text, job=JD)
    return make_rewrite(c, sid)


def by_id(out: dict) -> dict:  # type: ignore[type-arg]
    items = out["report_items"]
    ids = [i["check_id"] for i in items]
    assert len(ids) == len(set(ids))  # each check exactly once
    return {i["check_id"]: i for i in items}


def test_contract_and_initial_statuses(rw: TestClient) -> None:
    out = setup(rw)
    items = by_id(out)
    for it in items.values():
        assert set(it) == {
            "check_id", "title", "check_status", "report_message", "recommendation",
            "status", "message", "change_ids", "action",
        }  # fmt: skip
        assert it["check_status"] in ("warn", "fail")
    addr = items["searchability.contact_address"]
    assert addr["status"] == "needs_input" and addr["action"] == "location_form"
    wc = items.get("recruiter.word_count")
    assert wc is None or (wc["status"], wc["action"]) == ("cannot_fix", "facts_form")
    assert all(i["status"] != "pending" for i in items.values())


def test_location_flow_and_fixed_after_accept(rw: TestClient) -> None:
    out = setup(rw)
    rid = out["id"]
    r = rw.put(f"{P}/rewrites/{rid}/location", json=LOC)
    assert r.status_code == 200, r.text
    addr = by_id(r.json())["searchability.contact_address"]
    assert addr["status"] == "fixed" and addr["change_ids"] == ["c_location"]
    d = rw.delete(f"{P}/rewrites/{rid}/location")
    assert by_id(d.json())["searchability.contact_address"]["status"] == "needs_input"
    rw.put(f"{P}/rewrites/{rid}/location", json=LOC)
    acc = rw.patch(f"{P}/rewrites/{rid}", json={"accept_all": True})
    assert acc.status_code == 200, acc.text
    items = by_id(acc.json())
    for cid in ("recruiter.word_count", "formatting.page_count"):
        if cid in items:
            assert items[cid]["status"] in ("fixed", "cannot_fix"), items[cid]
            assert items[cid]["status"] != "proposed"


def test_long_resume_proposed_then_fixed_or_declined(rw: TestClient) -> None:
    sys.path.insert(0, str(Path(__file__).parent.parent / "rewrite"))
    from length_helpers import long_resume

    out = setup(rw, long_resume(6, 10))
    items = by_id(out)
    wc = items["recruiter.word_count"]
    assert wc["status"] == "proposed" and wc["change_ids"] and wc["action"] == "review_changes"
    acc = rw.patch(f"{P}/rewrites/{out['id']}", json={"accept_all": True}).json()
    after = by_id(acc)
    assert after["recruiter.word_count"]["status"] == "fixed"
    other = setup(rw, long_resume(5, 11))
    rej = rw.patch(f"{P}/rewrites/{other['id']}", json={"reject_all": True}).json()
    wc2 = by_id(rej)["recruiter.word_count"]
    assert wc2["status"] == "cannot_fix" and wc2["message"] == "You declined this change."


def test_old_draft_without_length_pages_does_not_500(rw: TestClient) -> None:
    from app.db.models import Rewrite

    rid = setup(rw)["id"]
    with rw.app.state.session_factory() as db:  # type: ignore[attr-defined]
        row = db.get(Rewrite, rid)
        meta = json.loads(row.options_json)
        for k in ("length", "pages", "has_address"):
            meta.pop(k, None)
        row.options_json = json.dumps(meta)
        db.commit()
    r = rw.get(f"{P}/rewrites/{rid}")
    assert r.status_code == 200, r.text
    assert r.json()["length"] is None and isinstance(r.json()["report_items"], list)
    items = by_id(r.json())
    assert items["searchability.contact_address"]["status"] == "needs_input"


def test_items_contain_no_resume_text(rw: TestClient) -> None:
    out = setup(rw)
    blob = json.dumps(out["report_items"])
    assert "sky.tester" not in blob and "Orbit Systems" not in blob


def test_report_items_not_persisted(rw: TestClient) -> None:
    from app.db.models import Rewrite

    rid = setup(rw)["id"]
    with rw.app.state.session_factory() as db:  # type: ignore[attr-defined]
        row = db.get(Rewrite, rid)
        blob = row.options_json + row.draft_json + row.estimate_json
    assert "report_items" not in blob and "needs_input" not in blob
