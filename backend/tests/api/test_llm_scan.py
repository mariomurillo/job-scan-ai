import pytest
from api_data import JOB_TEXT
from fastapi.testclient import TestClient

from app.llm.base import ExtractedSkill
from app.llm.none import NullExtractor
from app.llm.settings_store import ResolvedLlm, set_active_provider
from app.services import scan_service


def _post(client: TestClient, resume_id: str) -> list[str]:
    r = client.post("/api/v1/scans", json={"resume_id": resume_id, "job_text": JOB_TEXT})
    assert r.status_code == 201, r.text
    warnings: list[str] = r.json()["warnings"]
    return warnings


def test_default_has_no_llm_warning(client: TestClient, resume_id: str) -> None:
    assert not any(w.startswith("llm") for w in _post(client, resume_id))


def test_active_provider_without_key_warns(
    client: TestClient, resume_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("RESUMATCH_ANTHROPIC_API_KEY", raising=False)
    with client.app.state.session_factory() as db:  # type: ignore[attr-defined]
        set_active_provider(db, "anthropic")
    assert "llm_not_configured" in _post(client, resume_id)


def test_db_change_applies_to_next_scan_with_fake_adapter(
    client: TestClient, resume_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Fake:
        name = "fake"

        def extract(self, job_text: str, timeout_s: float = 8.0) -> list[ExtractedSkill]:
            return []

    seen: list[ResolvedLlm] = []

    def fake_get(resolved: ResolvedLlm) -> object:
        seen.append(resolved)
        return Fake() if resolved.provider == "ollama" else NullExtractor()

    monkeypatch.setattr(scan_service, "get_extractor", fake_get)
    assert "llm:fake" not in _post(client, resume_id)
    with client.app.state.session_factory() as db:
        set_active_provider(db, "ollama")
    assert "llm:fake" in _post(client, resume_id)
    assert seen[-1].provider == "ollama"
