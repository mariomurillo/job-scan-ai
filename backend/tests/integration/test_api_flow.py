from pathlib import Path

import golden_support as g
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

API = "/api/v1"


def test_full_http_flow(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    c = TestClient(create_app(settings))
    pdf = (g.CASES_DIR / "pdf_two_columns_table" / "resume.pdf").read_bytes()

    r = c.post(f"{API}/resumes", files={"file": ("resume.pdf", pdf, "application/pdf")})
    assert r.status_code == 201
    resume_id = r.json()["id"]
    assert r.json()["source_type"] == "pdf"
    uploads = list((settings.data_dir / "uploads").glob("*.pdf"))
    assert len(uploads) == 1

    s = c.post(
        f"{API}/scans",
        json={"resume_id": resume_id, "job_text": g.job_text("pdf_two_columns_table")},
    )
    assert s.status_code == 201
    scan = s.json()
    sid = scan["id"]
    assert c.get(f"{API}/scans/{sid}").json()["match_rate"] == scan["match_rate"]

    missing = [x["canonical"] for x in scan["skills"] if not x["matched"]]
    assert missing, "case should have at least one missing skill"
    p = c.patch(f"{API}/scans/{sid}", json={"excluded_skills": [missing[0]]})
    assert p.status_code == 200
    assert p.json()["match_rate"] >= scan["match_rate"]
    assert p.json()["excluded_skills"] == [missing[0]]
    assert c.get(f"{API}/scans/{sid}").json()["excluded_skills"] == [missing[0]]

    p = c.patch(f"{API}/scans/{sid}", json={"status": "applied"})
    assert p.json()["status"] == "applied"

    lst = c.get(f"{API}/scans").json()
    assert lst["total"] == 1 and lst["items"][0]["status"] == "applied"

    assert c.delete(f"{API}/resumes/{resume_id}").status_code == 204
    assert c.get(f"{API}/scans/{sid}").status_code == 404
    assert list((settings.data_dir / "uploads").glob("*.pdf")) == []
