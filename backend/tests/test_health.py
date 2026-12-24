from fastapi.testclient import TestClient

from app.scoring.weights import ENGINE_VERSION


def test_health(client: TestClient) -> None:
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "engine_version": ENGINE_VERSION}
