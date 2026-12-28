"""Plans 17b/17c2 over HTTP: contract, reject-restores, density export/apply, no 500s."""

import io
import sys
from pathlib import Path

import docx
import pytest
from fastapi.testclient import TestClient
from rewrite_api_helpers import JOB, P, make_scan

from app.config import Settings
from app.main import create_app
from app.services.rewrite_export_port import set_docx_exporter

sys.path.insert(0, str(Path(__file__).parent.parent / "rewrite"))
from length_helpers import long_resume  # noqa: E402
from p17_helpers import long_no_address  # noqa: E402

JD = JOB + " Java."


@pytest.fixture
def real(tmp_path):  # type: ignore[no-untyped-def]
    set_docx_exporter(None)
    c = TestClient(create_app(Settings(data_dir=tmp_path / "data")), base_url="http://localhost")
    yield c
    c.app.state.engine.dispose()  # type: ignore[attr-defined]
    set_docx_exporter(None)


def _create(c: TestClient, text: str, body: dict | None = None) -> dict:  # type: ignore[type-arg]
    _, sid = make_scan(c, text=text, job=JD)
    r = c.post(f"{P}/scans/{sid}/rewrite", json=body or {})
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def test_contract_fields_and_options(real: TestClient) -> None:
    out = _create(real, long_resume(6, 10))
    assert out["length"]["status"] in ("fixed", "partly_fixed")
    assert out["pages"]["is_estimate"] is True and out["pages"]["target"] == 2
    assert out["length"]["words_after_accepted"] >= out["length"]["words_after_all"]
    assert all(c["decision"] == "pending" for c in out["changes"] if c["id"].startswith("c_drop_"))
    r2 = real.post(f"{P}/scans/{out['scan_id']}/rewrite", json={"options": {"fit_length": False}})
    off = r2.json()
    assert off["length"] is None and off["pages"] is None
    bad = real.post(f"{P}/scans/{out['scan_id']}/rewrite", json={"options": {"x": 1}})
    assert bad.status_code == 422


def test_reject_each_drop_raises_words_and_never_500(real: TestClient) -> None:
    out = _create(real, long_resume(6, 10))
    rid = out["id"]
    ids = out["length"]["drop_change_ids"][:6]
    last = out["length"]["words_after_accepted"]
    real.patch(f"{P}/rewrites/{rid}", json={"accept_all": True})
    cur = real.get(f"{P}/rewrites/{rid}").json()
    last = cur["length"]["words_after_accepted"]
    for cid in ids:
        r = real.patch(f"{P}/rewrites/{rid}", json={"decisions": [
            {"change_id": cid, "decision": "rejected"}]})  # fmt: skip
        assert r.status_code == 200, r.text
        now = r.json()["length"]["words_after_accepted"]
        assert now > last
        last = now
    allr = real.patch(f"{P}/rewrites/{rid}", json={"reject_all": True})
    assert allr.status_code == 200


def test_density_accepted_is_honoured_by_export_and_apply(real: TestClient) -> None:
    out = _create(real, long_no_address(10, 9))
    rid = out["id"]
    assert out["pages"]["density_change_id"] == "c_density"
    real.patch(f"{P}/rewrites/{rid}", json={"accept_all": True})
    cur = real.get(f"{P}/rewrites/{rid}").json()
    assert cur["pages"]["density"] == "compact" and cur["pages"]["estimated_after_accepted"] <= 2
    e = real.post(f"{P}/rewrites/{rid}/export?format=docx")
    assert e.status_code == 200
    d = docx.Document(io.BytesIO(e.content))
    assert d.styles["Normal"].font.size.pt == 10
    a = real.post(f"{P}/rewrites/{rid}/apply", json={})
    assert a.status_code == 201, a.text
    scan = real.get(f"{P}/scans/{a.json()['scan_id']}").json()
    fs = next(c for c in scan["checks"] if c["id"] == "formatting.font_size")
    assert fs["status"] == "pass"


def test_density_rejected_exports_normal(real: TestClient) -> None:
    out = _create(real, long_no_address(10, 9))
    rid = out["id"]
    real.patch(f"{P}/rewrites/{rid}", json={"accept_all": True})
    real.patch(f"{P}/rewrites/{rid}", json={"decisions": [
        {"change_id": "c_density", "decision": "rejected"}]})  # fmt: skip
    e = real.post(f"{P}/rewrites/{rid}/export?format=docx")
    d = docx.Document(io.BytesIO(e.content))
    assert d.styles["Normal"].font.size.pt == 10.5


@pytest.mark.parametrize("seed", range(6))
def test_random_decisions_never_500(real: TestClient, seed: int) -> None:
    import random

    r = random.Random(seed)
    out = _create(real, long_resume(5 + seed % 3, 8 + seed))
    rid = out["id"]
    for c in out["changes"]:
        d = r.choice(["accepted", "rejected"])
        resp = real.patch(f"{P}/rewrites/{rid}", json={"decisions": [
            {"change_id": c["id"], "decision": d}]})  # fmt: skip
        assert resp.status_code in (200, 422), resp.text
    final = real.get(f"{P}/rewrites/{rid}")
    assert final.status_code == 200
