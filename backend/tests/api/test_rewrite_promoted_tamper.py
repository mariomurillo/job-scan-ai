"""Plan 19d: tampered stored model_json with fake `promoted` entries fails closed."""

import json

import pytest
from fact_api_helpers import add, bullet, setup
from rewrite_api_helpers import P
from test_rewrite_facts_limit import set_row

from app.db.models import Rewrite


def _tamper(c, rid: str, how: str) -> None:  # type: ignore[no-untyped-def]
    with c.app.state.session_factory() as db:
        d = json.loads(db.get(Rewrite, rid).model_json)
    if how == "flag":
        d["experience"][0]["promoted"] = True
    elif how == "fake_entry":
        first = d["experience"][0]
        d["experience"].append({"id": "p1", "title": first["title"], "company": None,
                                "dates": None, "location": None, "bullets": first["bullets"][:1],
                                "other": [], "promoted": True})  # fmt: skip
    elif how == "dangling":
        d["experience"].append({"id": "p1", "title": "s9999", "company": None, "dates": "s9998",
                                "location": None, "bullets": ["s9997"], "other": [],
                                "promoted": True})  # fmt: skip
    elif how == "future":
        d["model_version"] = 99
    set_row(c, rid, model_json=json.dumps(d))


@pytest.mark.parametrize("how", ["flag", "fake_entry", "dangling", "future"])
def test_tampered_model_never_serves_or_exports(rw, how: str) -> None:  # type: ignore[no-untyped-def]
    _, out = setup(rw)
    rid = out["id"]
    _tamper(rw, rid, how)
    calls = [
        rw.patch(f"{P}/rewrites/{rid}", json={"accept_all": True}),
        rw.post(f"{P}/rewrites/{rid}/export?format=txt"),
        rw.post(f"{P}/rewrites/{rid}/apply", json={}),
        add(rw, rid, bullet("p1")),
    ]
    for r in calls:
        assert r.status_code in (404, 409, 422), (how, r.status_code, r.text[:200])
    got = rw.get(f"{P}/rewrites/{rid}")
    assert got.status_code < 500


def test_regenerate_heals_a_tampered_draft(rw) -> None:  # type: ignore[no-untyped-def]
    _, out = setup(rw)
    rid = out["id"]
    _tamper(rw, rid, "fake_entry")
    r = rw.post(f"{P}/rewrites/{rid}/regenerate", json={})
    assert r.status_code == 200, r.text
    assert [o["id"] for o in r.json()["entry_options"]] == ["e1", "e2", "e3"]
    rw.patch(f"{P}/rewrites/{rid}", json={"accept_all": True})
    assert rw.post(f"{P}/rewrites/{rid}/export?format=txt").status_code == 200
