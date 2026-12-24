import logging
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm import http
from app.llm.errors import ProviderError
from app.llm.keys import KeyStore
from app.logging_config import RedactFilter
from app.main import create_app

KEY = "plainsecretvalue-0123456789"


def test_filter_patterns_and_values() -> None:
    f = RedactFilter(lambda: frozenset({KEY}))
    for raw in [
        f"x {KEY} y",
        "sk-abcdefghijklmnopqrstu",
        "AIza" + "a" * 25,
        "gsk_" + "a" * 25,
        "xai-" + "a" * 25,
        "Authorization: Bearer tok123",
        "x-goog-api-key: abc123",
    ]:
        out = f.redact(raw)
        assert "[REDACTED]" in out
        assert KEY not in out and "abcdefghijklmnopqrstu" not in out and "tok123" not in out


def test_logs_never_contain_key(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = create_app(Settings(data_dir=tmp_path))
    app.state.llm_keys = KeyStore({"RESUMATCH_OPENAI_API_KEY": KEY})
    # re-point the redaction source at this app's store
    from app.logging_config import install_redaction

    install_redaction(app.state.llm_keys.all_values)
    c = TestClient(app, base_url="http://localhost")

    def boom(*a: Any, **k: Any) -> dict[str, Any]:
        logging.getLogger("resumatch.llm").warning("failed with %s", KEY)
        raise ProviderError("auth_failed")

    monkeypatch.setattr(http, "post_json", boom)
    with caplog.at_level(logging.DEBUG):
        c.put("/api/v1/settings/llm", json={"provider": "openai", "consent": True})
        c.post("/api/v1/settings/llm/test", json={"provider": "openai"})
        r = c.post("/api/v1/resumes", data={"text": "Jane\nSkills: Python SQL\n" * 10})
        c.post(
            "/api/v1/scans",
            json={"resume_id": r.json()["id"], "job_text": "Python SQL engineer needed. " * 10},
        )
    text = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "[REDACTED]" in text and KEY not in text


def test_filter_keeps_tuple_args_for_uvicorn_access_formatter() -> None:
    import logging

    from app.logging_config import RedactFilter

    rec = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        "f",
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:1", "PUT", "/api/v1/x", "1.1", 200),
        None,
    )
    RedactFilter().filter(rec)
    assert isinstance(rec.args, tuple) and len(rec.args) == 5
    assert rec.getMessage().endswith("200")
