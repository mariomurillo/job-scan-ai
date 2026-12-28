"""Plan 19b2: old drafts show rewrite_outdated once; promoted jobs after regenerate."""
# ruff: noqa: E501

import json

import pytest
from fact_api_helpers import STMT, add, bullet, setup
from rewrite_api_helpers import P, resume_text
from test_rewrite_facts_limit import set_row

from app.parsing import parse_resume
from app.services import rewrite_source as source

JOB = "Lead Engineer, Globex Inc | Jan 2022 - Present\n- Led the platform team\n- Shipped billing\n"
PROMO = resume_text() + "\n\nAdditional Information\nLanguages: English\n" + JOB


def cv(monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    monkeypatch.setattr(source, "reparse_resume", lambda r, s: parse_resume(None, None, text))


def old_shape(c, rid: str, version: int = 1) -> None:  # type: ignore[no-untyped-def]
    """Rewrite the stored model_json the way a pre-plan-19 build wrote it."""
    with c.app.state.session_factory() as db:
        from app.db.models import Rewrite

        d = json.loads(db.get(Rewrite, rid).model_json)
    for k in ("model_version", "section_overrides", "promotion_skipped"):
        d.pop(k)
    for e in d["experience"]:
        e.pop("promoted")
        e.pop("tech_stack")
    if version == 2:
        d["model_version"] = 2
    set_row(c, rid, model_json=json.dumps(d))


@pytest.mark.parametrize("version", [1, 2])
def test_old_draft_requires_regeneration(rw, version: int) -> None:  # type: ignore[no-untyped-def]
    _, out = setup(rw)
    assert "rewrite_outdated" not in out["warnings"]
    assert "rewrite_outdated" not in rw.get(f"{P}/rewrites/{out['id']}").json()["warnings"]
    old_shape(rw, out["id"], version)
    got = rw.get(f"{P}/rewrites/{out['id']}").json()
    assert got["warnings"].count("rewrite_outdated") == 1
    url = f"{P}/rewrites/{out['id']}"
    for response in (
        rw.patch(url, json={"accept_all": True}),
        rw.post(f"{url}/export?format=txt"),
        rw.post(f"{url}/facts", json=bullet()),
    ):
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "rewrite_outdated"
    r = rw.post(f"{P}/rewrites/{out['id']}/regenerate", json={})
    assert r.status_code == 200 and "rewrite_outdated" not in r.json()["warnings"]
    assert rw.post(f"{url}/facts", json=bullet()).status_code == 201


def test_regenerate_promotes_and_keeps_facts(rw, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    _, out = setup(rw)
    rid = out["id"]
    assert add(rw, rid, bullet()).status_code == 201
    old_shape(rw, rid)
    cv(monkeypatch, PROMO)
    got = rw.post(f"{P}/rewrites/{rid}/regenerate", json={}).json()
    assert "rewrite_outdated" not in got["warnings"] and "fact_dropped" not in got["warnings"]
    assert got["user_facts"][0]["entry_ids"] == ["e1"] and STMT in got["preview_text"]
    assert "experience_promoted" in [w["code"] for w in got["trust"]["warnings"]]
    ids = [o["id"] for o in got["entry_options"]]
    assert ids == ["e1", "e2", "e3", "p1"]
    r = add(
        rw,
        rid,
        bullet(
            "p1",
            canonical="aws",
            statement="Deployed services on AWS for the Globex platform team.",
        ),
    )
    assert r.status_code == 201, r.text
    assert "Deployed services on AWS for the Globex" in r.json()["preview_text"]


def test_second_experience_section_ids_unique_fact_not_misattributed(rw, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    _, out = setup(rw)
    rid = out["id"]
    assert add(rw, rid, bullet()).status_code == 201
    second = (
        "\n\nExperience\nStaff Engineer, Zenith Labs | 2008 - 2009\n- Planned weekly releases\n"
    )
    cv(monkeypatch, resume_text() + second)
    got = rw.post(f"{P}/rewrites/{rid}/regenerate", json={}).json()
    ids = [o["id"] for o in got["entry_options"]]
    assert ids == ["e1", "e2", "e3", "e4"]
    facts = got["user_facts"]
    assert [f["entry_ids"] for f in facts] == [["e1"]] or "fact_dropped" in got["warnings"]
