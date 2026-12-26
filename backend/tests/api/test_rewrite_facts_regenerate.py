"""Plan 18c2: facts are revalidated on regenerate (synthetic data only)."""

import json

import pytest
from fact_api_helpers import STMT, add, bullet, setup, skills
from fastapi.testclient import TestClient
from rewrite_api_helpers import P, resume_text
from test_rewrite_facts_limit import set_row

from app.db.models import Scan
from app.parsing import parse_resume
from app.services import rewrite_source as source

ORBIT = "Software Engineer, Orbit Systems, 2012 - 2014"
EXTRA = "Staff Engineer, Zenith Labs, 2010 - 2011\n- Planned weekly releases for teams.\n"


def cv(monkeypatch: pytest.MonkeyPatch, old: str, new: str) -> None:
    text = resume_text().replace(old, new)
    monkeypatch.setattr(source, "reparse_resume", lambda r, s: parse_resume(None, None, text))


def regen(c: TestClient, rid: str) -> dict:  # type: ignore[type-arg]
    r = c.post(f"{P}/rewrites/{rid}/regenerate", json={})
    assert r.status_code == 200, r.text
    return r.json()


def test_entry_shifted_keeps_fact_under_same_company(rw, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    _, out = setup(rw)
    assert add(rw, out["id"], bullet()).status_code == 201
    cv(monkeypatch, ORBIT, EXTRA + ORBIT)
    got = regen(rw, out["id"])
    assert "fact_dropped" not in got["warnings"] and STMT in got["preview_text"]
    assert got["user_facts"][0]["entry_ids"] == ["e2"]
    lines = got["preview_text"].splitlines()
    above = [ln for ln in lines[: lines.index("- " + STMT)] if "Systems" in ln]
    assert above and "Zenith" not in "".join(lines[lines.index("- " + STMT) - 1 :][:1])


def test_changed_company_drops_fact_once(rw, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    _, out = setup(rw)
    add(rw, out["id"], bullet())
    add(rw, out["id"], skills())
    cv(monkeypatch, "Orbit Systems", "Other Corp")
    got = regen(rw, out["id"])
    assert got["warnings"].count("fact_dropped") == 2 and not got["user_facts"]
    assert STMT not in got["preview_text"]
    assert rw.get(f"{P}/rewrites/{out['id']}/facts").json()["items"] == []
    assert "fact_dropped" not in regen(rw, out["id"])["warnings"]


def test_skill_gone_from_job_drops_fact(rw) -> None:  # type: ignore[no-untyped-def]
    sid, out = setup(rw)
    add(rw, out["id"], bullet())
    with rw.app.state.session_factory() as db:  # type: ignore[attr-defined]
        s = db.get(Scan, sid)
        s.job_text = s.job_text.replace("Terraform", "Ansible")
        db.commit()
    got = regen(rw, out["id"])
    assert got["warnings"].count("fact_dropped") == 1 and STMT not in got["preview_text"]


def _stored(rw: TestClient, rid: str) -> list[dict]:  # type: ignore[type-arg]
    with rw.app.state.session_factory() as db:  # type: ignore[attr-defined]
        from app.db.models import Rewrite

        return json.loads(db.get(Rewrite, rid).user_facts_json)


TAMPER = [
    {"display": "10 years experience"},
    {"entry_fps": ["0" * 16]},
    {"entry_ids": ["e2"]},
    {"entry_ids": ["e99"], "entry_fps": []},
    {"entry_ids": [], "entry_fps": [], "target": "skills", "statement": None},
    {"canonical": "no-such-skill"},
    {"statement": "Led Kafka migration for 90 million users at Acme."},
    {"entry_ids": ["e1", "e1", "e1", "e1"]},
]


@pytest.mark.parametrize("patch", TAMPER)
def test_tampered_stored_facts_never_500_never_print(rw, patch) -> None:  # type: ignore[no-untyped-def]
    _, out = setup(rw)
    add(rw, out["id"], bullet())
    facts = _stored(rw, out["id"])
    facts[0].update(patch)
    set_row(rw, out["id"], user_facts_json=json.dumps(facts))
    r = rw.post(f"{P}/rewrites/{out['id']}/regenerate", json={})
    assert r.status_code in (200, 422), r.text
    if r.status_code == 200:
        txt = r.json()["preview_text"]
        assert "10 years" not in txt and "Kafka" not in txt and "Ansible" not in txt
        if "statement" not in patch or patch["statement"] == STMT:
            assert txt.count(STMT) <= 1
    assert rw.get(f"{P}/rewrites/{out['id']}").status_code == 200


def test_legacy_fact_adopts_fingerprints_and_is_stored(rw) -> None:  # type: ignore[no-untyped-def]
    _, out = setup(rw)
    add(rw, out["id"], bullet())
    f = _stored(rw, out["id"])[0]
    legacy = {k: v for k, v in f.items() if k not in ("entry_ids", "entry_fps", "display")}
    legacy["entry_id"] = f["entry_ids"][0]
    set_row(rw, out["id"], user_facts_json=json.dumps([legacy]))
    got = regen(rw, out["id"])
    assert STMT in got["preview_text"] and "fact_dropped" not in got["warnings"]
    s = _stored(rw, out["id"])[0]
    assert s["entry_fps"] == f["entry_fps"] and s["display"] == f["display"]


@pytest.mark.parametrize("patch", [{"display": "10 years experience"}, {"entry_fps": ["0" * 16]}])
def test_tampered_fact_never_reaches_export_or_apply(rw, patch) -> None:  # type: ignore[no-untyped-def]
    _, out = setup(rw)
    rid = out["id"]
    add(rw, rid, bullet())
    add(rw, rid, skills())
    facts = _stored(rw, rid)
    for f in facts:
        f.update(patch)
    set_row(rw, rid, user_facts_json=json.dumps(facts))
    ex = rw.post(f"{P}/rewrites/{rid}/export?format=txt", json={})
    assert ex.status_code in (200, 409, 422), ex.text[:200]
    if ex.status_code == 200:
        assert "10 years" not in ex.text and STMT not in ex.text
    ap = rw.post(f"{P}/rewrites/{rid}/apply", json={})
    assert ap.status_code < 500, ap.text[:200]
