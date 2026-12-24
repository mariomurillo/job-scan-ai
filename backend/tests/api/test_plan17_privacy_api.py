"""Plan 17f verifier: hostile location values, forged stored changes, no leaks (API level)."""

import logging

import pytest
from fastapi.testclient import TestClient
from rewrite_api_helpers import P, make_rewrite, make_scan, resume_text

from app.db.models import Rewrite
from app.schemas import ResumeDraft

NO_ADDR = resume_text().replace(" | Austin, TX", "")
HOSTILE = [
    "<script>alert(1)</script>", "Aus\ntin", "Aus\u202etin", "A" * 1000, "Aus\x00tin",
    "Austin\u200b", "Austin; DROP TABLE rewrites", "Zorb\u00e1ville", "http://x.io", "12345",
    "Austin\r\nX-Evil: 1", "  ", "",
]  # fmt: skip


def _setup(c: TestClient) -> str:
    _, sid = make_scan(c, text=NO_ADDR)
    return str(make_rewrite(c, sid)["id"])


@pytest.mark.parametrize("city", HOSTILE)
def test_hostile_city_is_422_and_never_echoed_or_logged(
    rw: TestClient,
    caplog,
    city: str,  # type: ignore[no-untyped-def]
) -> None:
    caplog.set_level(logging.DEBUG)
    rid = _setup(rw)
    r = rw.put(
        f"{P}/rewrites/{rid}/location", json={"city": city, "region": "TX", "attested": True}
    )
    assert r.status_code == 422, (city, r.status_code)
    probe = city.strip()[:20]
    if len(probe) >= 4 and probe.isascii() and probe.isprintable():
        assert probe not in r.text
        assert probe not in " ".join(x.getMessage() for x in caplog.records)
    assert rw.get(f"{P}/rewrites/{rid}").json()["user_location"] is None


@pytest.mark.parametrize("region", ["<b>", "Narnia", "TXX", "T", "Aus\ntria", "\u202eTX", "Mars"])
def test_hostile_region_is_422(rw: TestClient, region: str) -> None:
    rid = _setup(rw)
    r = rw.put(f"{P}/rewrites/{rid}/location", json={"city": "Austin", "region": region,
                                                       "attested": True})  # fmt: skip
    assert r.status_code == 422


def test_forged_density_and_location_changes_in_storage_never_break_export(
    rw: TestClient,
) -> None:
    rid = _setup(rw)
    rw.put(f"{P}/rewrites/{rid}/location", json={"city": "Austin", "region": "TX",
                                                   "attested": True})  # fmt: skip
    rw.patch(f"{P}/rewrites/{rid}", json={"accept_all": True})
    with rw.app.state.session_factory() as db:  # type: ignore[attr-defined]
        row = db.get(Rewrite, rid)
        d = ResumeDraft.model_validate_json(row.draft_json)
        ch = next(c for c in d.changes if c.id == "c_location")
        ch.after = "Boston, MA"
        d.changes.append(ch.model_copy(update={"id": "c_density", "op": "normalize_format",
                                               "item_ids": [], "before": None,
                                               "after": "5 pt"}))  # fmt: skip
        row.draft_json = d.model_dump_json()
        db.commit()
    for fmt in ("txt", "docx", "md"):
        r = rw.post(f"{P}/rewrites/{rid}/export?format={fmt}", json={})
        assert r.status_code in (200, 422), (fmt, r.status_code)
        assert b"Boston" not in r.content
    assert rw.get(f"{P}/rewrites/{rid}").status_code == 200
