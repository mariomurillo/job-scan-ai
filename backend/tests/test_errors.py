from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.errors import AppError
from app.main import create_app


def _app() -> FastAPI:
    app = create_app()

    @app.get("/boom")
    def boom() -> None:
        raise AppError("x", "y", field="job_text")

    class Body(BaseModel):
        n: int

    @app.post("/val")
    def val(b: Body) -> None:
        return None

    return app


def test_app_error() -> None:
    r = TestClient(_app()).get("/boom")
    assert r.status_code == 400
    assert r.json() == {"error": {"code": "x", "message": "y", "field": "job_text"}}


def test_validation_error_shape() -> None:
    r = TestClient(_app()).post("/val", json={"n": "abc"})
    assert r.status_code == 422
    body = r.json()["error"]
    assert body["code"] == "validation_error"
    assert body["field"] == "n"
