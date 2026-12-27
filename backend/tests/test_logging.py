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
        "method=POST route=/api/v1/scans status=201"
        in text
    )


def test_request_ids_routes_and_unexpected_errors_are_safe(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    from concurrent.futures import ThreadPoolExecutor

    app = create_app(Settings(data_dir=tmp_path))

    @app.get('/diagnostic/{resource}')
    def diagnostic(resource: str) -> None:
        logging.getLogger('resumatch.test').info('event=diagnostic operation=test')
        if resource == 'failure':
            raise RuntimeError('PRIVATE_EXCEPTION_MARKER')

    with TestClient(app, raise_server_exceptions=False) as client, caplog.at_level(logging.INFO):
        def send(value: str):
            return client.get(f'/diagnostic/{value}?q=PRIVATE_QUERY_MARKER')

        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = list(pool.map(send, ['PRIVATE_PATH_MARKER', 'failure']))
        assert first.status_code == 200
        assert second.status_code == 500
        assert first.headers['x-request-id'] != second.headers['x-request-id']
        assert second.json()['error']['code'] == 'internal_error'
        lines = [record.getMessage() for record in caplog.records]
        for response in (first, second):
            rid = response.headers['x-request-id']
            assert any('event=diagnostic' in line and rid in line for line in lines)
            assert any('route=/diagnostic/{resource}' in line and rid in line for line in lines)
        text = '\n'.join(lines)
        assert 'PRIVATE_PATH_MARKER' not in text
        assert 'PRIVATE_QUERY_MARKER' not in text
        assert 'PRIVATE_EXCEPTION_MARKER' not in text
