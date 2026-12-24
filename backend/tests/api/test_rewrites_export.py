"""POST /rewrites/{rid}/export (plan 16e2): contract, errors and security."""

import io
import zipfile

import pytest
from fastapi.testclient import TestClient
from rewrite_api_helpers import P, make_rewrite, make_scan

from app.db.models import Rewrite
from app.rewrite.export.pdf import pdf_available
from app.services import rewrite_export

TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "txt": "text/plain; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
}


def _ready(c: TestClient) -> str:
    _, sid = make_scan(c)
    rid = make_rewrite(c, sid)["id"]
    c.patch(f"{P}/rewrites/{rid}", json={"accept_all": True})
    return str(rid)


@pytest.mark.parametrize("fmt", ["docx", "txt", "md", "pdf"])
def test_export_formats(rw: TestClient, fmt: str) -> None:
    if fmt == "pdf" and not pdf_available():
        pytest.skip("reportlab not installed")
    rid = _ready(rw)
    r = rw.post(f"{P}/rewrites/{rid}/export?format={fmt}")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == TYPES[fmt]
    cd = r.headers["content-disposition"]
    assert cd == f'attachment; filename="resume-tailored-{rid[:8]}.{fmt}"'
    assert "sky" not in cd.lower() and "tester" not in cd.lower()
    if fmt == "docx":
        assert zipfile.ZipFile(io.BytesIO(r.content)).testzip() is None
    if fmt == "txt":
        assert "Sky Tester" in r.text


def test_default_format_is_docx_and_bad_format_is_422(rw: TestClient) -> None:
    rid = _ready(rw)
    assert rw.post(f"{P}/rewrites/{rid}/export").headers["content-type"] == TYPES["docx"]
    assert rw.post(f"{P}/rewrites/{rid}/export?format=rtf").status_code == 422


def test_pending_review_is_409(rw: TestClient) -> None:
    _, sid = make_scan(rw)
    rid = make_rewrite(rw, sid)["id"]
    r = rw.post(f"{P}/rewrites/{rid}/export?format=txt")
    assert r.status_code == 409 and r.json()["error"]["code"] == "review_incomplete"


def test_unknown_id_is_404(rw: TestClient) -> None:
    assert rw.post(f"{P}/rewrites/nope/export?format=txt").status_code == 404


def test_outdated_is_409(rw: TestClient) -> None:
    rid = _ready(rw)
    with rw.app.state.session_factory() as db:  # type: ignore[attr-defined]
        db.get(Rewrite, rid).implications_version = "old"
        db.commit()
    r = rw.post(f"{P}/rewrites/{rid}/export?format=txt")
    assert r.status_code == 409 and r.json()["error"]["code"] == "rewrite_outdated"


def test_failed_verification_is_422(rw: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    rid = _ready(rw)
    monkeypatch.setattr(
        rewrite_export,
        "enforce_draft",
        lambda d, *a, **k: d.model_copy(update={"failed": True}),
    )
    r = rw.post(f"{P}/rewrites/{rid}/export?format=txt")
    assert r.status_code == 422 and r.json()["error"]["code"] == "rewrite_failed_verification"


def test_pdf_unavailable_is_501_and_txt_works(
    rw: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    rid = _ready(rw)
    monkeypatch.setattr(rewrite_export, "pdf_available", lambda: False)
    r = rw.post(f"{P}/rewrites/{rid}/export?format=pdf")
    assert r.status_code == 501 and r.json()["error"]["code"] == "pdf_unavailable"
    assert rw.post(f"{P}/rewrites/{rid}/export?format=txt").status_code == 200


def test_security_dependencies(rw: TestClient) -> None:
    rid = _ready(rw)
    url = f"{P}/rewrites/{rid}/export?format=txt"
    assert TestClient(rw.app, base_url="http://testserver").post(url).status_code == 403
    assert rw.post(url, headers={"Origin": "http://evil.example"}).status_code == 403
    remote = TestClient(rw.app, base_url="http://localhost", client=("203.0.113.9", 5000))
    assert remote.post(url).status_code == 403
    codes = [rw.post(url).status_code for _ in range(12)]
    assert codes[-1] == 429
