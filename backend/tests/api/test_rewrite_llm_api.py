import json
import logging
from pathlib import Path
from typing import Any

import pytest
from fact_api_helpers import JOB_GAPS, bullet
from fastapi.testclient import TestClient
from rewrite_api_helpers import P, make_rewrite, make_scan, resume_text

from app.config import Settings
from app.llm import http
from app.llm.errors import ProviderError
from app.llm.keys import KeyStore
from app.main import create_app

KEY = "AIzaSECRETSECRETSECRET123456"
S = "/api/v1/settings/llm"
G = {"RESUMATCH_GEMINI_API_KEY": KEY}


def make(tmp_path: Path, env: dict[str, str] | None = None, **kw: Any) -> TestClient:
    app = create_app(Settings(data_dir=tmp_path / "d", **kw))
    app.state.llm_keys = KeyStore(env or {})
    return TestClient(app, base_url="http://localhost")


class Net:
    """Fake post_json: records payloads; `edit` builds the answer text from the prompt."""

    def __init__(self, mp: pytest.MonkeyPatch, answer: Any = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self.answer = answer
        mp.setattr(http, "post_json", self)

    def __call__(self, url, headers, payload, timeout_s, provider=""):  # type: ignore[no-untyped-def]
        self.calls.append({"url": url, "payload": payload, "timeout": timeout_s})
        prompt = (
            payload["contents"][0]["parts"][0]["text"]
            if "contents" in payload
            else payload["messages"][-1]["content"]
        )
        if isinstance(self.answer, BaseException) and "DATA:\n" in prompt:
            raise self.answer
        if "DATA:\n" not in prompt:  # the skills extractor of the scan, not the rewrite
            self.calls.pop()
            text = '{"skills":[]}'
        else:
            text = self.answer(prompt) if callable(self.answer) else (self.answer or '{"edits":[]}')
        if "generateContent" in url:
            return {"candidates": [{"content": {"parts": [{"text": text}]}}]}
        return {"message": {"content": text}}


def one_edit(prompt: str) -> str:
    data = json.loads(prompt.split("DATA:\n", 1)[1])
    it = next(i for i in data["items"] if not i["locked"])
    return json.dumps({"edits": [{"item_id": it["id"], "text": "Also, " + it["text"]}]})


def go_remote(c: TestClient, jd: bool = True, resume: bool = False) -> None:
    body: dict[str, Any] = {"provider": "gemini", "consent": jd}
    if resume:
        body["resume_consent"] = True
    assert c.put(S, json=body).status_code == 200


def test_none_provider_zero_calls_and_409(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    c = make(tmp_path)
    net = Net(monkeypatch)
    _, sid = make_scan(c)
    r = c.post(f"{P}/scans/{sid}/rewrite", json={"use_llm": True})
    assert r.status_code == 409 and r.json()["error"]["code"] == "llm_rewrite_unavailable"
    out = make_rewrite(c, sid)
    assert out["llm_rejected_edits"] == 0 and out["engine"] == "deterministic"
    assert net.calls == []


def test_remote_without_resume_consent_is_409_no_calls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = make(tmp_path, G)
    _, sid = make_scan(c)
    go_remote(c)
    net = Net(monkeypatch)
    r = c.post(f"{P}/scans/{sid}/rewrite", json={"use_llm": True})
    assert r.status_code == 409 and r.json()["error"]["code"] == "resume_consent_required"
    assert net.calls == []
    el = c.get(f"{P}/scans/{sid}/rewrite/eligibility").json()["llm"]
    assert el["available"] and el["needs_resume_consent"] and not el["resume_consent"]
    go_remote(c, resume=True)
    r = c.post(f"{P}/scans/{sid}/rewrite", json={"use_llm": True})
    assert r.status_code == 201 and len(net.calls) == 2


def test_consent_revocation_and_host_change(tmp_path: Path) -> None:
    c = make(tmp_path, G)
    go_remote(c, resume=True)
    g = next(p for p in c.get(S).json()["providers"] if p["id"] == "gemini")
    assert g["resume_consent"] and g["consent"]
    c.put(S, json={"target": "gemini", "consent": False})
    g = next(p for p in c.get(S).json()["providers"] if p["id"] == "gemini")
    assert not g["resume_consent"]


def test_env_only_resume_consent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    kw = {"llm_provider": "gemini", "llm_remote_consent": True}
    c = make(tmp_path, G, **kw)
    _, sid = make_scan(c)
    r = c.post(f"{P}/scans/{sid}/rewrite", json={"use_llm": True})
    assert r.json()["error"]["code"] == "resume_consent_required"
    c2 = make(tmp_path / "b", G, llm_resume_consent=True, **kw)
    net = Net(monkeypatch)
    _, sid2 = make_scan(c2)
    assert c2.post(f"{P}/scans/{sid2}/rewrite", json={"use_llm": True}).status_code == 201
    assert len(net.calls) == 2


def test_local_provider_needs_no_resume_consent_and_accepts_edit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = make(tmp_path)
    assert c.put(S, json={"provider": "ollama"}).status_code == 200
    net = Net(monkeypatch, one_edit)
    _, sid = make_scan(c)
    el = c.get(f"{P}/scans/{sid}/rewrite/eligibility").json()["llm"]
    assert el["available"] and not el["is_remote"] and el["resume_consent"]
    r = c.post(f"{P}/scans/{sid}/rewrite", json={"use_llm": True})
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["engine"] == "deterministic+llm"
    assert any(i["origin"] == "llm" and i["decision"] == "pending" for i in out["items"])
    assert net.calls[0]["timeout"] is not None


def test_provider_failure_gives_200_with_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = make(tmp_path)
    c.put(S, json={"provider": "ollama"})
    Net(monkeypatch, ProviderError("timeout"))
    _, sid = make_scan(c)
    r = c.post(f"{P}/scans/{sid}/rewrite", json={"use_llm": True})
    assert r.status_code == 201 and "llm_unavailable" in r.json()["warnings"]
    assert all(i["origin"] != "llm" for i in r.json()["items"])


@pytest.mark.parametrize("decision", ["pending", "accepted", "rejected"])
def test_rebuild_preserves_ai_bullet_and_decision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision: str
) -> None:
    c = make(tmp_path)
    assert c.put(S, json={"provider": "ollama"}).status_code == 200

    def bullet_edit(prompt: str) -> str:
        data = json.loads(prompt.split("DATA:\n", 1)[1])
        it = next(i for i in data["items"] if not i["locked"] and i["text"].startswith("Built"))
        return json.dumps({"edits": [{"item_id": it["id"], "text": "Also, " + it["text"]}]})

    net = Net(monkeypatch, bullet_edit)
    _, sid = make_scan(c, text=resume_text().replace(" | Austin, TX", ""), job=JOB_GAPS)
    created = c.post(f"{P}/scans/{sid}/rewrite", json={"use_llm": True})
    assert created.status_code == 201, created.text
    initial_calls = len(net.calls)
    out = created.json()
    prior = next(i for i in out["items"] if i["origin"] == "llm" and i["role"] == "bullet")
    path = f"{P}/rewrites/{out['id']}"
    if decision != "pending":
        change = next(ch for ch in out["changes"] if prior["id"] in ch["item_ids"])
        changed = c.patch(path, json={"decisions": [{"change_id": change["id"],
                                                    "decision": decision}]})  # fmt: skip
        assert changed.status_code == 200, changed.text

    location = c.put(f"{path}/location", json={"city": "Austin", "region": "TX", "attested": True})
    fact = c.post(f"{path}/facts", json=bullet())
    assert location.status_code == 200, location.text
    assert fact.status_code == 201, fact.text
    for response in (location, fact):
        rebuilt = response.json()
        assert rebuilt["engine"] == "deterministic+llm"
        assert "llm_edits_dropped" not in rebuilt["warnings"]
        item = next(i for i in rebuilt["items"] if i["origin"] == "llm")
        assert (item["text"], item["sources"], item["decision"]) == (
            prior["text"],
            prior["sources"],
            decision,
        )
        assert any(
            ch["decision"] == decision and item["id"] in ch["item_ids"] for ch in rebuilt["changes"]
        )
    assert len(net.calls) == initial_calls


def test_rebuild_preserves_ai_summary_and_rejection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = make(tmp_path)
    assert c.put(S, json={"provider": "ollama"}).status_code == 200
    first = (
        "Engineer focused on reliable delivery and clear documentation, including weekly "
        "planning meetings and status notes for the whole department and the platform team."
    )
    second = (
        "Worked on many deliveries with the team every week and organized planning meetings "
        "and clear documentation for the department across the platform."
    )
    source = (
        resume_text()
        .replace(" | Austin, TX", "")
        .replace(
            "Engineer focused on reliable delivery. Enjoys clear documentation.",
            f"{first} {second}",
        )
    )
    summary = f"{second} {first}"

    def answer(prompt: str) -> str:
        data = json.loads(prompt.split("DATA:\n", 1)[1])
        if "existing_summary" in data:
            assert "sky.tester@example.com" not in prompt
            return json.dumps({"summary": summary})
        return '{"edits":[]}'

    Net(monkeypatch, answer)
    _, sid = make_scan(c, text=source)
    created = c.post(f"{P}/scans/{sid}/rewrite", json={"use_llm": True})
    assert created.status_code == 201, created.text
    out = created.json()
    assert out["engine"] == "deterministic+llm"
    item = next(i for i in out["items"] if i["origin"] == "llm" and i["role"] == "summary")
    assert item["text"] == summary and item["decision"] == "pending"
    path = f"{P}/rewrites/{out['id']}"
    change = next(ch for ch in out["changes"] if item["id"] in ch["item_ids"])
    rejected = c.patch(
        path, json={"decisions": [{"change_id": change["id"], "decision": "rejected"}]}
    )
    assert rejected.status_code == 200, rejected.text
    location = c.put(f"{path}/location", json={"city": "Austin", "region": "TX", "attested": True})
    assert location.status_code == 200, location.text
    rebuilt = location.json()
    assert rebuilt["engine"] == "deterministic+llm"
    assert "llm_edits_dropped" not in rebuilt["warnings"]
    item = next(i for i in rebuilt["items"] if i["origin"] == "llm" and i["role"] == "summary")
    assert item["text"] == summary and item["decision"] == "rejected"
    assert f"{first} {second}" in rebuilt["preview_text"]


def test_use_llm_false_identical_with_provider_configured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = make(tmp_path)
    c.put(S, json={"provider": "ollama"})
    net = Net(monkeypatch, one_edit)
    _, sid = make_scan(c)
    a = make_rewrite(c, sid)
    c2 = make(tmp_path / "x")
    _, sid2 = make_scan(c2)
    b = make_rewrite(c2, sid2)
    for k in ("items", "changes", "estimate", "preview_text", "warnings", "llm_rejected_edits"):
        assert a[k] == b[k]
    assert net.calls == []


def test_logs_and_response_never_carry_text_or_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    c = make(tmp_path, G)
    go_remote(c, resume=True)
    Net(monkeypatch, one_edit)
    _, sid = make_scan(c)
    with caplog.at_level(logging.DEBUG):
        r = c.post(f"{P}/scans/{sid}/rewrite", json={"use_llm": True})
    assert r.status_code == 201
    logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert KEY not in logs and KEY not in r.text and "sky.tester" not in logs
    assert "Also," not in logs and "Orbit" not in logs
    assert "event=rewrite_llm" in logs


def test_rejected_fact_polish_is_restored_in_preview_export_and_apply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fact_api_helpers import STMT, add, setup

    from app.services.rewrite_export_port import set_docx_exporter

    set_docx_exporter(None)
    c = make(tmp_path)
    sid, original = setup(c)
    assert add(c, original["id"], bullet()).status_code == 201
    assert c.put(S, json={"provider": "ollama"}).status_code == 200

    def polish(prompt: str) -> str:
        data = json.loads(prompt.split("DATA:\n", 1)[1])
        item = next(i for i in data["items"] if i["text"] == STMT)
        return json.dumps({"edits": [{"item_id": item["id"], "text": "Also, " + STMT}]})

    Net(monkeypatch, polish)
    created = c.post(
        f"{P}/scans/{sid}/rewrite",
        json={
            "use_llm": True,
            "copy_facts_from": original["id"],
            "options": {"compose_summary": False},
        },
    )
    assert created.status_code == 201, created.text
    out = created.json()
    assert any(i["text"] == "Also, " + STMT and i["origin"] == "llm" for i in out["items"])
    url = f"{P}/rewrites/{out['id']}"
    reviewed = c.patch(url, json={"reject_all": True})
    assert reviewed.status_code == 200, reviewed.text
    exported = c.post(f"{url}/export?format=txt")
    assert exported.status_code == 200
    applied = c.post(f"{url}/apply")
    assert applied.status_code == 201, applied.text
    child = c.get(f"{P}/resumes/{applied.json()['resume_id']}")
    for text in (reviewed.json()["preview_text"], exported.text, child.text):
        assert text.count(STMT) == 1 and "Also, " + STMT not in text
    c.app.state.engine.dispose()
