"""Location through apply, copy, regenerate and old drafts (plan 17a2), real DOCX exporter."""

import pytest
from fastapi.testclient import TestClient
from rewrite_api_helpers import P, make_rewrite, make_scan, resume_text

from app.config import Settings
from app.db.models import Rewrite
from app.main import create_app
from app.services.rewrite_export_port import set_docx_exporter

LOC = {"city": "Austin", "region": "TX", "attested": True}
NO_ADDR = resume_text().replace(" | Austin, TX", "")


@pytest.fixture
def real(tmp_path):  # type: ignore[no-untyped-def]
    set_docx_exporter(None)
    c = TestClient(create_app(Settings(data_dir=tmp_path / "data")), base_url="http://localhost")
    yield c
    c.app.state.engine.dispose()  # type: ignore[attr-defined]
    set_docx_exporter(None)


def check(c: TestClient, scan_id: str) -> str:
    rep = c.get(f"{P}/scans/{scan_id}").json()
    found = [x for x in rep["checks"] if x["id"] == "searchability.contact_address"]
    assert found, "check not found"
    return str(found[0]["status"])


def test_child_scan_address_check_passes_only_with_location(real: TestClient) -> None:
    _, sid = make_scan(real, text=NO_ADDR)
    assert check(real, sid) != "pass"
    rid = make_rewrite(real, sid)["id"]
    real.put(f"{P}/rewrites/{rid}/location", json=LOC)
    real.patch(f"{P}/rewrites/{rid}", json={"accept_all": True})
    out = real.post(f"{P}/rewrites/{rid}/apply", json={}).json()
    assert check(real, out["scan_id"]) == "pass"


def test_facts_regenerate_and_copy_keep_the_location(real: TestClient) -> None:
    _, sid = make_scan(real, text=NO_ADDR, job="Python and Terraform engineer. " * 4)
    rid = make_rewrite(real, sid)["id"]
    real.put(f"{P}/rewrites/{rid}/location", json=LOC)
    r = real.post(f"{P}/rewrites/{rid}/regenerate", json={}).json()
    assert r["user_location"]["city"] == "Austin"
    new = real.post(f"{P}/scans/{sid}/rewrite", json={"copy_facts_from": rid}).json()
    assert new["user_location"]["region"] == "TX" and "Austin, TX" in new["preview_text"]
    assert real.delete(f"{P}/rewrites/{rid}/location").json()["user_location"] is None
    assert real.get(f"{P}/rewrites/{new['id']}").json()["user_location"]["city"] == "Austin"


def test_old_draft_without_meta_still_serves(real: TestClient) -> None:
    import json

    _, sid = make_scan(real, text=NO_ADDR)
    rid = make_rewrite(real, sid)["id"]
    with real.app.state.session_factory() as db:  # type: ignore[attr-defined]
        row = db.get(Rewrite, rid)
        meta = json.loads(row.options_json)
        meta.pop("has_address")
        row.options_json = json.dumps(meta)
        row.user_location_json = ""
        db.commit()
    out = real.get(f"{P}/rewrites/{rid}").json()
    assert out["user_location"] is None and out["location_needed"] is True


def test_corrupt_stored_location_fails_closed(real: TestClient) -> None:
    _, sid = make_scan(real, text=NO_ADDR)
    rid = make_rewrite(real, sid)["id"]
    real.put(f"{P}/rewrites/{rid}/location", json=LOC)
    with real.app.state.session_factory() as db:  # type: ignore[attr-defined]
        db.get(Rewrite, rid).user_location_json = "{not json"  # type: ignore[union-attr]
        db.commit()
    r = real.get(f"{P}/rewrites/{rid}")
    assert r.status_code == 200 and "Austin" not in r.json()["preview_text"]
