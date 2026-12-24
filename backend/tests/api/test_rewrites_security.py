import logging
import threading

from fastapi.testclient import TestClient
from rewrite_api_helpers import JOB, P, make_rewrite, make_scan, resume_text

from app.config import Settings
from app.main import create_app


def test_host_and_origin_checks(rw: TestClient, tmp_path) -> None:  # type: ignore[no-untyped-def]
    _, sid = make_scan(rw)
    bad_host = TestClient(rw.app, base_url="http://testserver")
    r = bad_host.get(f"{P}/scans/{sid}/rewrites")
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden_host"
    r = rw.post(f"{P}/scans/{sid}/rewrite", json={}, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden_origin"
    out = make_rewrite(rw, sid)
    r = rw.patch(
        f"{P}/rewrites/{out['id']}",
        json={"accept_all": True},
        headers={"Origin": "http://evil.example"},
    )
    assert r.status_code == 403
    r = rw.delete(f"{P}/rewrites/{out['id']}", headers={"Origin": "http://evil.example"})
    assert r.status_code == 403
    r = rw.post(f"{P}/scans/{sid}/rewrite", json={}, headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403


def test_non_local_client_rejected(rw: TestClient) -> None:
    _, sid = make_scan(rw)
    remote = TestClient(rw.app, base_url="http://localhost", client=("203.0.113.9", 5000))
    r = remote.post(f"{P}/scans/{sid}/rewrite", json={})
    assert r.status_code == 403 and r.json()["error"]["code"] == "non_local_client"


def test_rate_limit_eleventh_is_429(rw: TestClient) -> None:
    _, sid = make_scan(rw)
    codes = [rw.post(f"{P}/scans/{sid}/rewrite", json={}).status_code for _ in range(11)]
    assert codes[:10] == [201] * 10 and codes[10] == 429


def test_no_resume_text_in_logs_or_keys_in_responses(
    rw: TestClient,
    caplog,
    monkeypatch,  # type: ignore[no-untyped-def]
) -> None:
    monkeypatch.setenv("RESUMATCH_OPENAI_API_KEY", "sk-secret-value-123456")
    caplog.set_level(logging.DEBUG)
    text = resume_text()
    _, sid = make_scan(rw, text)
    out = make_rewrite(rw, sid)
    rw.patch(f"{P}/rewrites/{out['id']}", json={"accept_all": True})
    rw.patch(f"{P}/rewrites/{out['id']}", json={"text": "Sky Tester wrote this"})
    rw.post(f"{P}/rewrites/{out['id']}/apply", json={})
    logs = "\n".join(r.getMessage() for r in caplog.records)
    frags = [ln.strip("- ") for ln in text.splitlines() if len(ln.strip()) > 25]
    frags += [w for w in JOB.split(". ") if len(w) > 20]
    assert len(frags) >= 10
    assert not [f for f in frags if f in logs]
    assert "sky.tester@example.com" not in logs
    for path in ("rewrites/" + out["id"], f"scans/{sid}/rewrite/eligibility"):
        assert "sk-secret" not in rw.get(f"{P}/{path}").text


def test_concurrent_apply_is_idempotent(rw: TestClient) -> None:
    _, sid = make_scan(rw)
    out = make_rewrite(rw, sid)
    rw.patch(f"{P}/rewrites/{out['id']}", json={"accept_all": True})
    results: list[str] = []

    def go() -> None:
        r = rw.post(f"{P}/rewrites/{out['id']}/apply", json={})
        results.append(r.json().get("scan_id", r.text))

    ts = [threading.Thread(target=go) for _ in range(3)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(set(results)) == 1
    lin = rw.get(f"{P}/scans/{results[0]}/lineage").json()["items"]
    assert len(lin) == 2


def test_apply_without_exporter_is_501(tmp_path) -> None:  # type: ignore[no-untyped-def]
    c = TestClient(create_app(Settings(data_dir=tmp_path / "d")), base_url="http://localhost")
    from app.services.rewrite_export_port import set_docx_exporter

    set_docx_exporter(None)  # create_app registers the real exporter (16e2)
    _, sid = make_scan(c)
    out = make_rewrite(c, sid)
    c.patch(f"{P}/rewrites/{out['id']}", json={"accept_all": True})
    r = c.post(f"{P}/rewrites/{out['id']}/apply", json={})
    assert r.status_code == 501 and r.json()["error"]["code"] == "export_unavailable"
