"""Confirmed-fact privacy in provider requests and logs (synthetic data only)."""

import json
import logging
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path[:0] = [str(Path(__file__).parents[1] / "api")]
from fact_api_helpers import JOB_GAPS, STMT, add, bullet  # noqa: E402
from rewrite_api_helpers import P, make_scan  # noqa: E402
from test_rewrite_llm_api import G, go_remote, make  # noqa: E402

from app.llm import http  # noqa: E402

AI_JOB = JOB_GAPS + " We also value query optimization work."


class Spy:
    def __init__(self, mp: pytest.MonkeyPatch) -> None:
        self.bodies: list[str] = []
        mp.setattr(http, "post_json", self)

    def __call__(self, url, headers, payload, timeout_s, provider=""):  # type: ignore[no-untyped-def]
        self.bodies.append(json.dumps(payload))
        text = payload["contents"][0]["parts"][0]["text"]
        out: dict[str, Any] = {"edits": []} if "DATA:\n" in text else {
            "skills": [{"name": "query optimization", "category": "hard"}]}  # fmt: skip
        return {"candidates": [{"content": {"parts": [{"text": json.dumps(out)}]}}]}


def flow(
    tmp_path: Path,
    mp: pytest.MonkeyPatch,
    *,
    polish_user_facts: bool = True,
) -> tuple[Spy, dict, list[str]]:  # type: ignore[type-arg]
    c = make(tmp_path, G)
    go_remote(c, resume=True)
    spy = Spy(mp)
    _, sid = make_scan(c, job=AI_JOB)
    out = c.post(f"{P}/scans/{sid}/rewrite", json={}).json()
    rid = out["id"]
    labels = [o["label"] for o in out["entry_options"]]
    ai = {
        "canonical": "query optimization",
        "target": "skills",
        "entry_ids": ["e1"],
        "attested": True,
    }
    reply = [add(c, rid, bullet()), add(c, rid, ai), add(c, rid, bullet(entry_ids=["zz"]))]
    assert reply[0].status_code == 201 and reply[1].status_code == 201, [
        x.text[:200] for x in reply
    ]
    fid = reply[0].json()["user_facts"][0]["id"]
    n = len(spy.bodies)
    got = c.post(f"{P}/scans/{sid}/rewrite", json={
        "use_llm": True, "copy_facts_from": rid,
        "options": {"polish_user_facts": polish_user_facts},
    })  # fmt: skip
    assert got.status_code == 201, got.text[:300]
    assert got.json()["user_facts"], "facts must be copied"
    rid = got.json()["id"]
    assert "entry_fps" not in got.text and "entry_fps" not in c.get(f"{P}/rewrites/{rid}").text
    c.post(f"{P}/rewrites/{rid}/export?format=txt", json={})
    c.post(f"{P}/rewrites/{rid}/apply", json={})
    c.delete(f"{P}/rewrites/{rid}/facts/{fid}")
    return spy, {"n": n, "fps": got.json()["user_facts"]}, labels


@pytest.mark.parametrize("polish_user_facts", [True, False])
def test_provider_receives_only_permitted_fact_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, polish_user_facts: bool
) -> None:
    spy, info, labels = flow(tmp_path, monkeypatch, polish_user_facts=polish_user_facts)
    after = "\n".join(spy.bodies[info["n"] :])
    assert after, "the regenerate must have called the provider"
    assert (STMT in after) is polish_user_facts
    assert "entry_ids" not in after and "entry_fps" not in after and "attested" not in after
    assert all(lb not in after for lb in labels)
    for raw in spy.bodies[info["n"] :]:
        payload = json.loads(raw)
        text = payload["contents"][0]["parts"][0]["text"]
        if "DATA:\n" in text:
            data = json.loads(text.split("DATA:\n", 1)[1])
            non_jd = {k: v for k, v in data.items() if k not in ("jd_target", "job_description")}
            assert "query optimization" not in json.dumps(non_jd).lower()


def test_logs_never_carry_facts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    _, info, labels = flow(tmp_path, monkeypatch)
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert STMT not in text and "Provisioned cloud" not in text
    assert all(lb not in text for lb in labels)
    assert "entry_fps" not in text
