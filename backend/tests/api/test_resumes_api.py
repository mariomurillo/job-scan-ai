import io
import zipfile
from pathlib import Path

from api_data import JOB_TEXT, RESUME_TEXT
from fastapi.testclient import TestClient

from app.config import Settings


def _docx_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", "<x/>")
    return buf.getvalue()


def test_create_resume_text_ok(client: TestClient) -> None:
    r = client.post("/api/v1/resumes", data={"text": RESUME_TEXT, "name": "mine"})
    assert r.status_code == 201
    body = r.json()
    assert body["source_type"] == "text" and body["name"] == "mine"
    assert (
        client.get(f"/api/v1/resumes/{body['id']}").json()["parsed"]["text"].startswith("Jane Doe")
    )
    assert len(client.get("/api/v1/resumes").json()["items"]) == 1


def test_create_resume_both_inputs_422(client: TestClient) -> None:
    r = client.post(
        "/api/v1/resumes",
        data={"text": RESUME_TEXT},
        files={"file": ("a.pdf", b"%PDF-1.4 x", "application/pdf")},
    )
    assert r.status_code == 422
    assert r.json()["error"] == {
        "code": "validation_error",
        "message": r.json()["error"]["message"],
        "field": "resume_file",
    }
    assert client.post("/api/v1/resumes").status_code == 422


def test_create_resume_wrong_magic_415(client: TestClient) -> None:
    r = client.post(
        "/api/v1/resumes", files={"file": ("a.pdf", b"just plain text", "application/pdf")}
    )
    assert r.status_code == 415
    assert r.json()["error"]["code"] == "unsupported_type"
    assert r.json()["error"]["field"] == "resume_file"


def test_create_resume_too_large_413(client: TestClient) -> None:
    r = client.post(
        "/api/v1/resumes", files={"file": ("a.pdf", b"%PDF-" + b"x" * 2000, "application/pdf")}
    )
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "file_too_large"


def test_short_and_long_text(client: TestClient, settings: Settings) -> None:
    r = client.post("/api/v1/resumes", data={"text": "too short"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "empty_document"
    assert r.json()["error"]["field"] == "resume_text"
    r = client.post("/api/v1/resumes", data={"text": "x" * (settings.max_text_chars + 1)})
    assert r.status_code == 422 and r.json()["error"]["code"] == "text_too_long"


def test_resume_dedup_same_sha(client: TestClient) -> None:
    a = client.post("/api/v1/resumes", data={"text": RESUME_TEXT})
    b = client.post("/api/v1/resumes", data={"text": RESUME_TEXT})
    assert (a.status_code, b.status_code) == (201, 200)
    assert a.json()["id"] == b.json()["id"]
    assert len(client.get("/api/v1/resumes").json()["items"]) == 1


def test_docx_magic_passes_validation(client: TestClient, settings: Settings) -> None:
    # The parser stub (plan 03) rejects files; real parser accepts. Validation must reach it.
    r = client.post("/api/v1/resumes", files={"file": ("a.docx", _docx_bytes(), "x/y")})
    assert r.status_code in (201, 422)
    assert r.status_code != 415


def test_delete_resume_cascades(client: TestClient, resume_id: str, settings: Settings) -> None:
    scan = client.post("/api/v1/scans", json={"resume_id": resume_id, "job_text": JOB_TEXT})
    assert scan.status_code == 201
    assert client.delete(f"/api/v1/resumes/{resume_id}").status_code == 204
    assert client.get(f"/api/v1/scans/{scan.json()['id']}").status_code == 404
    assert client.get(f"/api/v1/resumes/{resume_id}").status_code == 404
    assert client.delete(f"/api/v1/resumes/{resume_id}").status_code == 404


def test_file_stored_deduped_and_deleted(client: TestClient, settings: Settings) -> None:
    import pytest

    from app.schemas import ParsedDocument
    from app.services import resume_service

    mp = pytest.MonkeyPatch()
    mp.setattr(
        resume_service,
        "parse_resume",
        lambda data, filename, text: ParsedDocument(
            source_type="pdf", filename=filename, text="hello " * 50, page_count=1, word_count=50
        ),
    )
    try:
        pdf = b"%PDF-1.4 hello"
        a = client.post("/api/v1/resumes", files={"file": ("../evil.pdf", pdf, "x/y")})
        b = client.post("/api/v1/resumes", files={"file": ("other.pdf", pdf, "x/y")})
    finally:
        mp.undo()
    assert (a.status_code, b.status_code) == (201, 200)
    files = list(Path(settings.data_dir, "uploads").iterdir())
    assert len(files) == 1 and files[0].suffix == ".pdf"
    assert a.json()["name"] == "evil.pdf"
    assert client.delete(f"/api/v1/resumes/{a.json()['id']}").status_code == 204
    assert list(Path(settings.data_dir, "uploads").iterdir()) == []
