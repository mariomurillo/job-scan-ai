import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm.keys import KeyStore
from app.main import create_app


@pytest.mark.parametrize("level", [logging.INFO, logging.DEBUG])
def test_settings_and_catalog_routes_do_not_log_url_or_search_values(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, level: int
) -> None:
    app = create_app(Settings(data_dir=tmp_path))
    app.state.llm_keys = KeyStore({})
    client = TestClient(app, base_url="http://localhost")
    url_marker = "PRIVATE_SETTINGS_URL_MARKER"
    search_marker = "PRIVATE_CATALOG_SEARCH_MARKER"

    with caplog.at_level(level):
        settings = client.get(f"/api/v1/settings/llm?return_to=https://example.test/{url_marker}")
        valid_catalog = client.get(
            f"/api/v1/settings/llm/providers/openai/models?search={search_marker}"
        )
        catalog = client.get(
            f"/api/v1/settings/llm/providers/{url_marker}/models?search={search_marker}"
        )

    assert settings.status_code == 200
    assert valid_catalog.status_code == 200
    assert catalog.status_code == 404
    messages = "\n".join(record.getMessage() for record in caplog.records)
    assert "route=/api/v1/settings/llm " in messages
    assert "route=/api/v1/settings/llm/providers/{provider_id}/models" in messages
    assert "event=http_request" in messages
    assert "event=model_catalog" in messages
    assert url_marker not in messages
    assert search_marker not in messages
