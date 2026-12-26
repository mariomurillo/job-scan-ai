"""Fuzz the decision and fact endpoints: never a 500, always a structured answer (plan 16g)."""

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from flow_helpers import P, create, scan_case
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.config import Settings
from app.main import create_app
from app.security import RateLimiter

sys.path.insert(0, str(Path(__file__).parents[1] / "rewrite"))
from corpus import CASES  # noqa: E402

TEXTS = st.one_of(
    st.text(max_size=300),
    st.sampled_from([
        "Provisioned cloud infrastructure with Terraform for the platform team.",
        "Managed Terraform and AWS and Kubernetes and Docker pipelines for 12 teams in 2021.",
        "Used Terraform \u200b to provision environments for the whole platform team.",
        "Terraform " * 60, "Wrote Terraform at Globex Corp for the platform team every week.",
        "Contact me at a@b.com about Terraform modules for the platform group.",
    ]),
)  # fmt: skip


@pytest.fixture(scope="module")
def ctx(tmp_path_factory):  # type: ignore[no-untyped-def]
    app = create_app(Settings(data_dir=tmp_path_factory.mktemp("fuzz") / "d"))
    app.state.rewrite_limiter = RateLimiter(10**9)
    c = TestClient(app, base_url="http://localhost", raise_server_exceptions=False)
    rw = create(c, scan_case(c, CASES[0]))
    entry = next(i["entry_id"] for i in rw["items"] if i["entry_id"])
    return c, rw, entry


def _ok(r) -> None:  # type: ignore[no-untyped-def]
    assert r.status_code < 500, r.text
    body = r.json()
    assert "error" in body if r.status_code >= 400 else "id" in body, body


def change_ids(rw: dict) -> list[str]:  # type: ignore[type-arg]
    return [c["id"] for c in rw["changes"]] or ["c1"]


@settings(max_examples=60, deadline=None, suppress_health_check=list(HealthCheck))
@given(data=st.data())
def test_decisions_never_500(ctx, data) -> None:  # type: ignore[no-untyped-def]
    c, rw, _ = ctx
    ids = change_ids(rw) + ["zzz", "", "c0", "../x"]
    dec = st.fixed_dictionaries({
        "change_id": st.sampled_from(ids) | st.text(max_size=12),
        "decision": st.sampled_from(["accepted", "rejected", "pending", "maybe", ""]),
    })  # fmt: skip
    body = {"decisions": data.draw(st.lists(dec, max_size=8))}
    if data.draw(st.booleans()):
        body["accept_all"] = data.draw(st.booleans())
        body["reject_all"] = data.draw(st.booleans())
    if data.draw(st.booleans()):
        body["extra"] = 1
    _ok(c.patch(f"{P}/rewrites/{rw['id']}", json=body))
    for raw in ('{"decisions": 5}', "[]", "null", '{"decisions":[null]}'):
        _ok(c.patch(f"{P}/rewrites/{rw['id']}", content=raw,
                    headers={"content-type": "application/json"}))  # fmt: skip


@settings(max_examples=80, deadline=None, suppress_health_check=list(HealthCheck))
@given(
    canonical=st.sampled_from(["terraform", "aws", "java", "python", "nope", "", "TERRAFORM"]),
    target=st.sampled_from(["skills", "bullet", "other"]),
    entry=st.sampled_from([None, "e1", "e2", "e99", ""]),
    statement=st.none() | TEXTS,
    attested=st.sampled_from([True, False, None]),
)
def test_facts_never_500(ctx, canonical, target, entry, statement, attested) -> None:  # type: ignore[no-untyped-def]
    c, rw, real_entry = ctx
    entry = real_entry if entry == "e1" else entry
    body = {"canonical": canonical, "target": target, "entry_ids": [] if entry is None else [entry],
            "statement": statement, "attested": attested}  # fmt: skip
    r = c.post(f"{P}/rewrites/{rw['id']}/facts", json=body)
    _ok(r)
    if r.status_code == 201:  # keep the draft clean for the next example
        for f in r.json()["user_facts"]:
            assert c.delete(f"{P}/rewrites/{rw['id']}/facts/{f['id']}").status_code == 200


def test_unknown_ids_and_bad_verbs_are_structured(ctx) -> None:  # type: ignore[no-untyped-def]
    c, rw, _ = ctx
    for url in ("/rewrites/nope", "/rewrites/nope/facts", "/rewrites/nope/export"):
        r = c.get(P + url)
        if r.status_code != 405:  # GET on the POST-only export is a plain 405
            _ok(r)
    _ok(c.delete(f"{P}/rewrites/{rw['id']}/facts/zz"))
    _ok(c.post(f"{P}/rewrites/{rw['id']}/export", params={"format": "exe"}))


ANY = st.recursive(
    st.none() | st.booleans() | st.integers() | st.text(max_size=40),
    lambda s: st.lists(s, max_size=4) | st.dictionaries(st.text(max_size=6), s, max_size=3),
    max_leaves=6,
)
WEIRD = st.sampled_from(
    ["x" * 4000, "e1\u200b", "\u202eterraform", "t\u0301erraform", "\U0001f600", "e\x00"]
)


@settings(max_examples=80, deadline=None, suppress_health_check=list(HealthCheck))
@given(
    canonical=ANY | WEIRD, target=ANY | st.sampled_from(["skills", "bullet"]),
    entry_ids=ANY | st.lists(WEIRD | st.just("e1"), max_size=5),
    statement=ANY | WEIRD, attested=ANY | st.booleans(), extra=st.booleans(),
)  # fmt: skip
def test_facts_raw_payload_never_500(
    ctx, canonical, target, entry_ids, statement, attested, extra
) -> None:  # type: ignore[no-untyped-def]
    c, rw, _ = ctx
    body = {"canonical": canonical, "target": target, "entry_ids": entry_ids,
            "statement": statement, "attested": attested}  # fmt: skip
    if extra:
        body["entry_id"] = "e1"
    r = c.post(f"{P}/rewrites/{rw['id']}/facts", json=body)
    _ok(r)
    if r.status_code == 201:
        for f in r.json()["user_facts"]:
            assert "entry_fps" not in f
            assert c.delete(f"{P}/rewrites/{rw['id']}/facts/{f['id']}").status_code == 200
    _ok(c.get(f"{P}/rewrites/{rw['id']}"))
    assert c.get(f"{P}/rewrites/{rw['id']}/facts").status_code == 200
