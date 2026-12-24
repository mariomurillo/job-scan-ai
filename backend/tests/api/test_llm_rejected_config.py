from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_rejected_adapter_config_is_reported(tmp_path: Path) -> None:
    app = create_app(Settings(data_dir=tmp_path, llm_provider="ollama", llm_model="bad model!"))
    c = TestClient(app)
    r = c.post("/api/v1/resumes", data={"text": "Jane\nSkills: Python SQL\n" * 10})
    s = c.post(
        "/api/v1/scans",
        json={"resume_id": r.json()["id"], "job_text": "Python SQL engineer needed. " * 10},
    )
    assert s.status_code == 201
    assert "llm_not_configured" in s.json()["warnings"]
