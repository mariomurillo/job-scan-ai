import pytest
from api_data import JOB_TEXT
from fastapi.testclient import TestClient

from app.llm.base import ExtractedSkill
from app.llm.none import NullExtractor
from app.llm.settings_store import ResolvedLlm, set_active_provider
from app.services import scan_service

JOB = JOB_TEXT + "\nExperience with dbt and Snowflakeish tooling is a plus."


class Fake:
    name = "fake"
    calls = 0

    def extract(self, job_text: str, timeout_s: float = 8.0) -> list[ExtractedSkill]:
        Fake.calls += 1
        return [ExtractedSkill(name="dbt", category="hard")]


@pytest.fixture
def llm_client(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    Fake.calls = 0

    def fake_get(resolved: ResolvedLlm) -> object:
        return Fake() if resolved.provider == "ollama" else NullExtractor()

    monkeypatch.setattr(scan_service, "get_extractor", fake_get)
    with client.app.state.session_factory() as db:  # type: ignore[attr-defined]
        set_active_provider(db, "ollama")
    return client


def _create(client: TestClient, resume_id: str) -> dict:  # type: ignore[type-arg]
    r = client.post("/api/v1/scans", json={"resume_id": resume_id, "job_text": JOB})
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def _patch(client: TestClient, sid: str, body: dict) -> object:  # type: ignore[type-arg]
    return client.patch(f"/api/v1/scans/{sid}", json=body)


def test_exclude_llm_skill_ok(llm_client: TestClient, resume_id: str) -> None:
    scan = _create(llm_client, resume_id)
    assert any(s["canonical"] == "dbt" for s in scan["skills"])
    r = _patch(llm_client, scan["id"], {"excluded_skills": ["dbt"]})
    assert r.status_code == 200, r.text  # type: ignore[attr-defined]
    body = r.json()  # type: ignore[attr-defined]
    dbt = next(s for s in body["skills"] if s["canonical"] == "dbt")
    assert dbt["excluded"] is True
    assert "llm:fake" in body["warnings"]


def test_patch_does_not_call_provider(llm_client: TestClient, resume_id: str) -> None:
    scan = _create(llm_client, resume_id)
    _patch(llm_client, scan["id"], {"excluded_skills": ["dbt"]})
    _patch(llm_client, scan["id"], {"excluded_skills": []})
    assert Fake.calls == 1


def test_unknown_skill_still_422(llm_client: TestClient, resume_id: str) -> None:
    scan = _create(llm_client, resume_id)
    r = _patch(llm_client, scan["id"], {"excluded_skills": ["nope-skill"]})
    assert r.status_code == 422  # type: ignore[attr-defined]


def test_job_title_patch_keeps_llm_skills(llm_client: TestClient, resume_id: str) -> None:
    scan = _create(llm_client, resume_id)
    r = _patch(llm_client, scan["id"], {"job_title": "Data Engineer II"})
    body = r.json()  # type: ignore[attr-defined]
    assert any(s["canonical"] == "dbt" for s in body["skills"])
    assert "llm:fake" in body["warnings"]


def test_provider_change_does_not_affect_old_scan(llm_client: TestClient, resume_id: str) -> None:
    scan = _create(llm_client, resume_id)
    with llm_client.app.state.session_factory() as db:  # type: ignore[attr-defined]
        set_active_provider(db, "none")
    r = _patch(llm_client, scan["id"], {"excluded_skills": ["dbt"]})
    body = r.json()  # type: ignore[attr-defined]
    assert "llm:fake" in body["warnings"]
    assert Fake.calls == 1
