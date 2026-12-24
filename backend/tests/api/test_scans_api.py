import pytest
from api_data import JOB_TEXT
from fastapi.testclient import TestClient

from app import scoring
from app.schemas import JobAnalysis, JobSkill, ParsedDocument, ScanReport, SkillMatch
from app.scoring.weights import ENGINE_VERSION
from app.services import scan_service


def _scan(client: TestClient, resume_id: str, **extra: object) -> dict[str, object]:
    r = client.post("/api/v1/scans", json={"resume_id": resume_id, "job_text": JOB_TEXT, **extra})
    assert r.status_code == 201, r.text
    body: dict[str, object] = r.json()
    return body


def test_health_and_meta(client: TestClient) -> None:
    assert client.get("/api/v1/health").json() == {"status": "ok", "engine_version": ENGINE_VERSION}
    meta = client.get("/api/v1/meta").json()
    assert meta["limits"]["min_job_text_chars"] == 100 and "taxonomy_version" in meta


def test_create_scan_ok(client: TestClient, resume_id: str) -> None:
    created = _scan(client, resume_id, job_title="Data Analyst", company="Acme")
    ScanReport.model_validate(created)
    fetched = client.get(f"/api/v1/scans/{created['id']}").json()
    assert fetched == created
    assert fetched["job_title"] == "Data Analyst" and fetched["status"] == "saved"
    assert [g["group"] for g in fetched["group_summary"]] == [
        "searchability",
        "hard_skills",
        "soft_skills",
        "recruiter",
        "formatting",
    ]


def test_create_scan_short_jd_422(client: TestClient, resume_id: str) -> None:
    r = client.post("/api/v1/scans", json={"resume_id": resume_id, "job_text": "short"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "job_text_too_short"
    assert r.json()["error"]["field"] == "job_text"


def test_create_scan_unknown_resume_404(client: TestClient) -> None:
    r = client.post("/api/v1/scans", json={"resume_id": "nope", "job_text": JOB_TEXT})
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    assert client.get("/api/v1/scans/nope").status_code == 404


def test_list_scans_pagination_and_filter(client: TestClient, resume_id: str) -> None:
    ids = [str(_scan(client, resume_id, company=f"Co{i}")["id"]) for i in range(25)]
    r = client.get("/api/v1/scans", params={"limit": 10, "offset": 20}).json()
    assert len(r["items"]) == 5 and r["total"] == 25
    assert r["items"][0]["resume_name"]
    assert client.patch(f"/api/v1/scans/{ids[0]}", json={"status": "applied"}).status_code == 200
    f = client.get("/api/v1/scans", params={"status": "applied"}).json()
    assert f["total"] == 1 and f["items"][0]["id"] == ids[0]
    q = client.get("/api/v1/scans", params={"q": "co24"}).json()
    assert q["total"] == 1
    assert client.get("/api/v1/scans", params={"status": "bogus"}).status_code == 422
    assert client.get("/api/v1/scans", params={"limit": 101}).status_code == 422


def test_patch_status(client: TestClient, resume_id: str) -> None:
    s = _scan(client, resume_id)
    r = client.patch(f"/api/v1/scans/{s['id']}", json={"status": "offer", "notes": "hi"})
    assert r.status_code == 200 and r.json()["status"] == "offer"
    assert r.json()["created_at"] == s["created_at"]
    assert client.get(f"/api/v1/scans/{s['id']}").json()["status"] == "offer"
    bad = client.patch(f"/api/v1/scans/{s['id']}", json={"status": "nope"})
    assert bad.status_code == 422 and bad.json()["error"]["field"] == "status"
    assert client.patch(f"/api/v1/scans/{s['id']}", json={}).status_code == 422


def test_patch_unknown_skill_422(client: TestClient, resume_id: str) -> None:
    s = _scan(client, resume_id)
    r = client.patch(f"/api/v1/scans/{s['id']}", json={"excluded_skills": ["zzz"]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "unknown_skill"


def test_patch_exclusions_recomputes(
    client: TestClient, resume_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    sk = JobSkill(canonical="sql", display="SQL", category="hard", jd_count=1, importance=1.0)
    monkeypatch.setattr(
        scan_service,
        "analyze_job",
        lambda t, jt=None, c=None: JobAnalysis(text=t, job_title=jt, skills=[sk]),
    )

    def fake_match(
        job: JobAnalysis, resume: ParsedDocument, excluded: set[str]
    ) -> list[SkillMatch]:
        return [
            SkillMatch(
                canonical="sql",
                display="SQL",
                category="hard",
                jd_count=1,
                resume_count=0,
                matched=False,
                match_type="none",
                importance=1.0,
                excluded="sql" in excluded,
                credit=0.0,
            )
        ]

    monkeypatch.setattr(scan_service, "match_skills", fake_match)
    monkeypatch.setattr(
        scan_service,
        "compute_match_rate",
        lambda skills, checks, job: (
            (100, "high", scoring.ScoreBreakdown())
            if skills[0].excluded
            else (10, "low", scoring.ScoreBreakdown())
        ),
    )
    s = _scan(client, resume_id)
    assert s["match_rate"] == 10
    r = client.patch(f"/api/v1/scans/{s['id']}", json={"excluded_skills": ["sql"]}).json()
    assert r["match_rate"] == 100 and r["skills"][0]["excluded"] is True
    assert r["id"] == s["id"] and r["created_at"] == s["created_at"]
    assert r["excluded_skills"] == ["sql"]
    assert r["group_summary"][1] == {"group": "hard_skills", "total": 0, "issues": 0}
    assert client.get(f"/api/v1/scans/{s['id']}").json() == r


def test_delete_scan(client: TestClient, resume_id: str) -> None:
    s = _scan(client, resume_id)
    assert client.delete(f"/api/v1/scans/{s['id']}").status_code == 204
    assert client.get(f"/api/v1/scans/{s['id']}").status_code == 404


def test_openapi_lists_endpoints(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    for p in [
        "/api/v1/health",
        "/api/v1/meta",
        "/api/v1/resumes",
        "/api/v1/resumes/{resume_id}",
        "/api/v1/scans",
        "/api/v1/scans/{scan_id}",
    ]:
        assert p in paths
