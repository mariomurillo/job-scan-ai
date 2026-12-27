"""Plan 19d: a promoted job through scan, draft, fact, export and apply (synthetic data)."""

import io
import sys
from pathlib import Path

import docx
import pytest
from fact_api_helpers import JOB_GAPS, STMT, add, bullet
from fastapi.testclient import TestClient
from rewrite_api_helpers import P, make_rewrite, make_scan

from app.config import Settings
from app.main import create_app
from app.rewrite.export.pdf import pdf_available
from app.services.rewrite_export_port import set_docx_exporter

sys.path.insert(0, str(Path(__file__).parents[1] / "rewrite"))
from corpus.resumes_promoted import POSITIVES  # noqa: E402

TEXT = next(p for p in POSITIVES if p.id == "P_ADDL_TITLE").text


@pytest.fixture
def real(tmp_path):  # type: ignore[no-untyped-def]
    set_docx_exporter(None)
    c = TestClient(create_app(Settings(data_dir=tmp_path / "data")), base_url="http://localhost")
    yield c
    c.app.state.engine.dispose()  # type: ignore[attr-defined]
    set_docx_exporter(None)


def _ready(c: TestClient) -> tuple[str, dict]:  # type: ignore[type-arg]
    _, sid = make_scan(c, text=TEXT, job=JOB_GAPS)
    out = make_rewrite(c, sid)
    return sid, out


def test_entry_options_include_promoted_and_warning(real: TestClient) -> None:
    _, out = _ready(real)
    opts = {o["id"]: o for o in out["entry_options"]}
    assert list(opts) == ["e1", "e2", "p1"] and "Globex" in opts["p1"]["label"]
    assert "experience_promoted" in {w["code"] for w in out["trust"]["warnings"]}


def test_fact_on_promoted_entry_exports_once(real: TestClient) -> None:
    _, out = _ready(real)
    rid = out["id"]
    r = add(real, rid, bullet("p1"))
    assert r.status_code == 201, r.text
    real.patch(f"{P}/rewrites/{rid}", json={"accept_all": True})
    txt = real.post(f"{P}/rewrites/{rid}/export?format=txt").text
    assert txt.count(STMT) == 1 and txt.count("Globex Inc") == 1
    assert txt.index("Globex Inc") < txt.index(STMT) < txt.index("Acme Corp") < txt.index("Initech")
    docx_bytes = real.post(f"{P}/rewrites/{rid}/export?format=docx").content
    text = "\n".join(p.text for p in docx.Document(io.BytesIO(docx_bytes)).paragraphs)
    assert text.count(STMT) == 1 and text.count("Globex Inc") == 1
    assert "Experience" in text


@pytest.mark.parametrize("fmt", ["txt", "docx", *(["pdf"] if pdf_available() else [])])
def test_export_is_reparsed_with_the_job_present(real: TestClient, fmt: str) -> None:
    from app.parsing import parse_resume
    from app.rewrite import build_resume_model

    _, out = _ready(real)
    rid = out["id"]
    add(real, rid, bullet("p1"))
    real.patch(f"{P}/rewrites/{rid}", json={"accept_all": True})
    data = real.post(f"{P}/rewrites/{rid}/export?format={fmt}").content
    doc = (
        parse_resume(None, None, data.decode())
        if fmt == "txt"
        else parse_resume(data, f"x.{fmt}", None)
    )
    assert "Globex Inc" in doc.text and doc.text.count("Globex Inc") == 1
    assert len(build_resume_model(doc).experience) == 3


def test_apply_rescans_with_the_skill(real: TestClient) -> None:
    sid, out = _ready(real)
    rid = out["id"]
    before = real.get(f"{P}/scans/{sid}").json()
    tf = next(k for k in before["skills"] if k["canonical"] == "terraform")
    assert not tf["matched"]
    add(real, rid, bullet("p1"))
    real.patch(f"{P}/rewrites/{rid}", json={"accept_all": True})
    r = real.post(f"{P}/rewrites/{rid}/apply", json={})
    assert r.status_code == 201, r.text
    child = real.get(f"{P}/scans/{r.json()['scan_id']}").json()
    tf = next(k for k in child["skills"] if k["canonical"] == "terraform")
    assert tf["matched"] and "Globex Inc" in real.get(f"{P}/resumes/{child['resume_id']}").text


def test_fact_on_promoted_entry_survives_regenerate(real: TestClient) -> None:
    _, out = _ready(real)
    rid = out["id"]
    assert add(real, rid, bullet("p1")).status_code == 201
    got = real.post(f"{P}/rewrites/{rid}/regenerate", json={}).json()
    assert [f["entry_ids"] for f in got["user_facts"]] == [["p1"]]
    assert "fact_dropped" not in got["warnings"] and STMT in got["preview_text"]
