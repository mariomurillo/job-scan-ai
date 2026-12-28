"""What leaves the machine, over the synthetic corpus, through a captured HTTP seam (16g)."""

import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path[:0] = [str(Path(__file__).parents[1] / "rewrite"), str(Path(__file__).parents[1] / "api")]
from corpus import CASES, Case  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.llm import http  # noqa: E402
from app.llm.keys import KeyStore  # noqa: E402
from app.main import create_app  # noqa: E402
from app.parsing import parse_resume  # noqa: E402
from app.rewrite import build_resume_model  # noqa: E402

P, S = "/api/v1", "/api/v1/settings/llm"
KEY = "AIzaSECRETSECRETSECRET123456"
OK = [c for c in CASES if not c.blocked]
STMT = "Provisioned cloud infrastructure with Terraform for the platform team."


class Cap:
    """Captures every outbound payload; answers the extractor and the rewrite benignly."""

    def __init__(self, mp: pytest.MonkeyPatch) -> None:
        self.bodies: list[str] = []
        mp.setattr(http, "post_json", self)

    def rewrite_calls(self) -> list[str]:
        return [b for b in self.bodies if "DATA:" in b]

    def __call__(self, url, headers, payload, timeout_s, provider=""):  # type: ignore[no-untyped-def]
        self.bodies.append(json.dumps({"url": url, "payload": payload}, ensure_ascii=False))
        prompt = json.dumps(payload)
        text = '{"edits":[]}' if "DATA:" in prompt else '{"skills":[]}'
        if "generateContent" in url:
            return {"candidates": [{"content": {"parts": [{"text": text}]}}]}
        return {"message": {"content": text}}


def client(tmp_path: Path, resume_consent: bool) -> TestClient:
    app = create_app(Settings(data_dir=tmp_path / "d"))
    app.state.llm_keys = KeyStore({"RESUMATCH_GEMINI_API_KEY": KEY})
    c = TestClient(app, base_url="http://localhost")
    body: dict[str, Any] = {"provider": "gemini", "consent": True}
    if resume_consent:
        body["resume_consent"] = True
    assert c.put(S, json=body).status_code == 200
    return c


def upload(c: TestClient, case: Case) -> tuple[str, str]:
    if case.data is not None:
        r = c.post(f"{P}/resumes", files={"file": (case.filename, case.data)})
    else:
        r = c.post(f"{P}/resumes", data={"text": case.text})
    rid = r.json()["id"]
    s = c.post(f"{P}/scans", json={"resume_id": rid, "job_text": case.jd})
    assert s.status_code == 201, s.text
    return rid, s.json()["id"]


def secrets_of(case: Case) -> set[str]:
    doc = parse_resume(case.data, case.filename, case.text)
    m = build_resume_model(doc)
    out = set(doc.contact.emails) | set(doc.contact.phones) | set(doc.contact.urls)
    kinds = ("name", "entry_company", "entry_dates", "entry_location", "contact")
    for sp in m.spans.values():
        if sp.kind in kinds:
            out.add(" ".join(sp.text.split()))
            if sp.kind == "name":
                out |= set(re.findall(r"[^\W\d_]{3,}", sp.text))
    if doc.contact.address_text:
        out.add(doc.contact.address_text)
    return {s for s in out if len(s.strip()) >= 3}


@pytest.mark.parametrize("case", OK, ids=[c.id for c in OK])
def test_scan_and_consented_rewrite_send_no_identity(case, tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    cap = Cap(monkeypatch)
    c = client(tmp_path, resume_consent=True)
    rid, sid = upload(c, case)
    doc = parse_resume(case.data, case.filename, case.text)
    for line in (ln.strip() for ln in doc.text.splitlines()):  # plan 13 regression
        assert len(line) < 25 or not any(line in b for b in cap.bodies), line
    cap.bodies.clear()
    r = c.post(f"{P}/scans/{sid}/rewrite", json={"use_llm": True})
    assert r.status_code == 201, r.text
    sent = cap.rewrite_calls()
    assert sent
    for body in cap.bodies:
        low = body.lower()
        for s in [*secrets_of(case), rid, sid, "cv.docx", "cv.pdf"]:
            if case.filename is None and s.startswith("cv."):
                continue
            assert s.lower() not in low, f"{s!r} left the machine"


FACT_CASES = [OK[0], OK[2]]


@pytest.mark.parametrize("case", FACT_CASES, ids=[c.id for c in FACT_CASES])
def test_only_redacted_user_fact_wording_is_sent(case, tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    cap = Cap(monkeypatch)
    c = client(tmp_path, resume_consent=True)
    _, sid = upload(c, case)
    rw = c.post(f"{P}/scans/{sid}/rewrite", json={}).json()
    gaps = [g["canonical"] for g in rw["gaps"]]
    if "terraform" not in gaps:
        pytest.skip("terraform is not a gap here")
    entry = next(i["entry_id"] for i in rw["items"] if i["entry_id"])
    doc = parse_resume(case.data, case.filename, case.text)
    model = build_resume_model(doc)
    company_id = next(e.company for e in model.experience if e.id == entry)
    assert company_id is not None
    company = model.spans[company_id].text
    statement = STMT.rstrip(".") + f" at {company}."
    f = c.post(f"{P}/rewrites/{rw['id']}/facts", json={
        "canonical": "terraform", "target": "bullet", "entry_ids": [entry],
        "statement": statement, "attested": True})  # fmt: skip
    assert f.status_code == 201, f.text
    cap.bodies.clear()
    r = c.post(f"{P}/scans/{sid}/rewrite", json={"use_llm": True, "copy_facts_from": rw["id"]})
    assert r.status_code == 201
    sent = cap.rewrite_calls()
    assert any(re.search(re.escape(STMT[:-1]) + r" at \[COMPANY_\d+\]", body) for body in sent)
    for body in sent:
        assert all(s.lower() not in body.lower() for s in secrets_of(case))
        assert all(field not in body for field in ("entry_ids", "entry_fps", "attested"))


@pytest.mark.parametrize("mode", ["no_flag", "no_consent", "none_provider"])
def test_no_consent_means_zero_calls(mode: str, tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    cap = Cap(monkeypatch)
    c = client(tmp_path, resume_consent=False)
    if mode == "none_provider":
        c.put(S, json={"provider": "none"})
    _, sid = upload(c, OK[0])
    cap.bodies.clear()
    body = {} if mode == "no_flag" else {"use_llm": True}
    r = c.post(f"{P}/scans/{sid}/rewrite", json=body)
    assert r.status_code == (201 if mode == "no_flag" else 409)
    assert cap.bodies == []


def test_revoking_consent_blocks_again(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    cap = Cap(monkeypatch)
    c = client(tmp_path, resume_consent=True)
    _, sid = upload(c, OK[0])
    assert c.post(f"{P}/scans/{sid}/rewrite", json={"use_llm": True}).status_code == 201
    c.put(S, json={"target": "gemini", "resume_consent": False})
    cap.bodies.clear()
    r = c.post(f"{P}/scans/{sid}/rewrite", json={"use_llm": True})
    assert r.status_code == 409
    assert r.json()["error"]["code"] in ("resume_consent_required", "llm_rewrite_unavailable")
    assert cap.bodies == []


@pytest.mark.parametrize("case", OK[:4], ids=[c.id for c in OK[:4]])
def test_logs_and_responses_hold_no_resume_text_or_key(case, tmp_path, monkeypatch, caplog) -> None:  # type: ignore[no-untyped-def]
    import logging

    Cap(monkeypatch)
    caplog.set_level(logging.DEBUG)
    c = client(tmp_path, resume_consent=True)
    _, sid = upload(c, case)
    rw = c.post(f"{P}/scans/{sid}/rewrite", json={"use_llm": True}).json()
    c.patch(f"{P}/rewrites/{rw['id']}", json={"accept_all": True})
    c.post(f"{P}/rewrites/{rw['id']}/export", params={"format": "txt"})
    c.post(f"{P}/rewrites/{rw['id']}/apply")
    doc = parse_resume(case.data, case.filename, case.text)
    logs = "\n".join(r.getMessage() for r in caplog.records)
    assert KEY not in logs
    for line in (ln.strip() for ln in doc.text.splitlines()):
        assert len(line) < 25 or line not in logs, line
    for s in secrets_of(case):
        assert s not in logs, s
    assert KEY not in json.dumps(c.get(S).json())
    assert KEY not in json.dumps(c.get(f"{P}/rewrites/{rw['id']}").json())
    for f in (tmp_path / "d").rglob("*"):
        if f.is_file():
            assert KEY.encode() not in f.read_bytes(), f.name
