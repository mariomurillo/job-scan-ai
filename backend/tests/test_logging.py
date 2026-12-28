import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

MARKER = "ZZUNIQUEMARKERZZ"


def test_logs_have_ephemeral_request_id_but_not_cv_text(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    client = TestClient(create_app(Settings(data_dir=tmp_path)))
    cv = f"Jane Doe\njane@example.com\nSkills: Python, SQL {MARKER}\n" * 10
    job = ("We need a Python and SQL engineer with strong communication. " * 5) + MARKER[::-1]
    with caplog.at_level(logging.DEBUG):
        r = client.post("/api/v1/resumes", data={"name": "cv", "text": cv})
        assert r.status_code == 201, r.text
        s = client.post("/api/v1/scans", json={"resume_id": r.json()["id"], "job_text": job})
        assert s.status_code == 201, s.text
    request_id = s.headers["x-request-id"]
    text = "\n".join(rec.getMessage() for rec in caplog.records)
    assert MARKER not in text
    assert MARKER[::-1] not in text
    assert request_id in text
    assert "scan_id" not in text
    assert (
        "event=http_request operation=http stage=complete outcome=success "
        "method=POST route=/api/v1/scans status=201" in text
    )


def test_request_ids_routes_and_unexpected_errors_are_safe(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    from concurrent.futures import ThreadPoolExecutor

    app = create_app(Settings(data_dir=tmp_path))

    @app.get("/diagnostic/{resource}")
    def diagnostic(resource: str) -> None:
        logging.getLogger("resumatch.test").info("event=diagnostic operation=test")
        if resource == "failure":
            raise RuntimeError("PRIVATE_EXCEPTION_MARKER")

    with TestClient(app, raise_server_exceptions=False) as client, caplog.at_level(logging.INFO):

        def send(value: str):
            return client.get(f"/diagnostic/{value}?q=PRIVATE_QUERY_MARKER")

        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = list(pool.map(send, ["PRIVATE_PATH_MARKER", "failure"]))
        assert first.status_code == 200
        assert second.status_code == 500
        assert first.headers["x-request-id"] != second.headers["x-request-id"]
        assert second.json()["error"]["code"] == "internal_error"
        lines = [record.getMessage() for record in caplog.records]
        for response in (first, second):
            rid = response.headers["x-request-id"]
            assert any("event=diagnostic" in line and rid in line for line in lines)
            assert any("route=/diagnostic/{resource}" in line and rid in line for line in lines)
        text = "\n".join(lines)
        assert "PRIVATE_PATH_MARKER" not in text
        assert "PRIVATE_QUERY_MARKER" not in text
        assert "PRIVATE_EXCEPTION_MARKER" not in text


def test_health_is_silent_and_5xx_is_logged_once_at_error_level(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    app = create_app(Settings(data_dir=tmp_path, log_level="not-a-level"))

    @app.get("/diagnostic/failure")
    def failure() -> None:
        raise RuntimeError("PRIVATE_5XX_MARKER")

    with TestClient(app, raise_server_exceptions=False) as client:
        caplog.clear()
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert not any("event=http_request" in rec.getMessage() for rec in caplog.records)

        caplog.clear()
        failed = client.get("/diagnostic/failure")

    assert failed.status_code == 500
    request_id = failed.headers["x-request-id"]
    summaries = [rec for rec in caplog.records if "event=http_request" in rec.getMessage()]
    assert len(summaries) == 1
    assert summaries[0].levelno == logging.ERROR
    assert "route=/diagnostic/failure status=500" in summaries[0].getMessage()
    assert request_id in summaries[0].getMessage()
    assert "PRIVATE_5XX_MARKER" not in summaries[0].getMessage()
    assert logging.getLogger("resumatch").level == logging.INFO


@pytest.mark.parametrize("level", [logging.INFO, logging.DEBUG])
@pytest.mark.parametrize("code", ["timeout", "auth_failed", "invalid_response"])
def test_scan_provider_failure_is_classified_without_sensitive_data(
    caplog: pytest.LogCaptureFixture, level: int, code: str
) -> None:
    from app.llm.errors import ProviderError
    from app.services.scan_service import _call_extractor

    class FailedExtractor:
        name = "PRIVATE_PROVIDER_MARKER"

        def extract(self, text: str, timeout: float):
            try:
                raise ValueError("PRIVATE_RESPONSE_MARKER https://PRIVATE_URL_MARKER")
            except ValueError as exc:
                raise ProviderError(code) from exc

    with caplog.at_level(level):
        record, warnings = _call_extractor(
            FailedExtractor(), "PRIVATE_MODEL_MARKER", True, "PRIVATE_JOB_MARKER"
        )
    assert record is None and warnings == ["llm_unavailable"]
    text = "\n".join(record.getMessage() for record in caplog.records)
    assert "fallback=deterministic" in text
    assert f"error={code}" in text
    assert "provider=unknown" in text
    assert all(
        marker not in text
        for marker in (
            "PRIVATE_PROVIDER_MARKER",
            "PRIVATE_RESPONSE_MARKER",
            "PRIVATE_URL_MARKER",
            "PRIVATE_MODEL_MARKER",
            "PRIVATE_JOB_MARKER",
        )
    )


@pytest.mark.parametrize("level", [logging.INFO, logging.DEBUG])
def test_http_4xx_summary_is_utc_and_excludes_sensitive_request_data(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, level: int
) -> None:
    app = create_app(Settings(data_dir=tmp_path))
    client = TestClient(app)
    secret = "PRIVATE_HTTP4XX_MARKER"

    with caplog.at_level(level):
        response = client.post(
            f"/api/v1/resumes?search={secret}",
            json={"name": secret, "text": secret},
        )

    assert response.status_code == 422
    request_id = response.headers["x-request-id"]
    summaries = [r for r in caplog.records if "event=http_request" in r.getMessage()]
    assert len(summaries) == 1
    summary = summaries[0]
    assert summary.levelno == logging.INFO
    assert "outcome=rejected" in summary.getMessage()
    assert "status=422" in summary.getMessage()
    assert "route=/api/v1/resumes" in summary.getMessage()
    assert request_id in summary.getMessage()

    # Check the configured formatter itself; caplog's message-only records do not
    # include timestamps, so format a captured record with the production formatter.
    from app.logging_config import UTCFormatter

    rendered = UTCFormatter("%(asctime)s %(message)s", "%Y-%m-%dT%H:%M:%S%z").format(summary)
    assert rendered[19:24] == "+0000"
    captured = "\n".join(r.getMessage() for r in caplog.records)
    assert secret not in captured


@pytest.mark.parametrize("level", [logging.INFO, logging.DEBUG])
def test_successful_provider_logs_do_not_contain_request_or_response_data(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch, level: int
) -> None:
    from app.llm.openai import OpenAIExtractor
    from app.llm.registry import PROVIDERS

    markers = (
        "PRIVATE_CV_MARKER",
        "PRIVATE_JOB_MARKER",
        "PRIVATE_FACT_MARKER",
        "PRIVATE_LOCATION_MARKER",
        "PRIVATE_FILENAME_MARKER",
        "PRIVATE_QUERY_MARKER",
        "PRIVATE_URL_MARKER",
        "PRIVATE_KEY_MARKER",
        "PRIVATE_RESPONSE_MARKER",
    )
    adapter = OpenAIExtractor(PROVIDERS["openai"], "PRIVATE_MODEL_MARKER", None, markers[7])

    def fake_post(url, headers, payload, timeout, *, provider):
        return {
            "choices": [
                {
                    "finish_reason": markers[8],
                    "message": {"content": '{"skills": []}'},
                }
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 2},
            "diagnostic": markers[8],
        }

    monkeypatch.setattr("app.llm._common.http.post_json", fake_post)
    with caplog.at_level(level, logger="resumatch.llm.usage"):
        assert adapter.extract(" ".join(markers)) == []
    text = "\n".join(record.getMessage() for record in caplog.records)
    assert "event=llm_usage" in text
    assert all(marker not in text for marker in (*markers, "PRIVATE_MODEL_MARKER"))
    if level == logging.DEBUG:
        assert "finish_reason=unknown" in text


def test_http_error_logs_safe_status_and_allowlisted_provider_code_only(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.llm import http as llm_http
    from app.llm.openai import OpenAIExtractor
    from app.llm.registry import PROVIDERS
    from app.services.scan_service import _call_extractor

    adapter = OpenAIExtractor(PROVIDERS["openai"], "gpt-6-luna", None, "sk-test-secret-1234567890")

    def fake_open(req, timeout_s, max_bytes=llm_http.MAX_RESPONSE_BYTES):
        body = (
            b'{"error":{"message":"PRIVATE_ERROR_BODY","code":"unsupported_value",'
            b'"type":"invalid_request_error"}}'
        )
        return 400, body

    monkeypatch.setattr(llm_http, "_open", fake_open)
    with caplog.at_level(logging.DEBUG):
        record, warnings = _call_extractor(adapter, "gpt-6-luna", True, "Need Python")
    assert record is None and warnings == ["llm_unavailable"]
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "error=bad_request" in text
    assert "http_status=400" in text
    assert "provider_code=unsupported_value" in text
    assert "PRIVATE_ERROR_BODY" not in text
    assert "gpt-6-luna" not in text

