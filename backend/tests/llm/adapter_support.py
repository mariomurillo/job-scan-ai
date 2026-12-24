"""Helpers for adapter tests: a fake post_json that records calls."""

import json
from typing import Any

import pytest

from app.llm import http
from app.llm.errors import ProviderError

SKILLS_JSON = json.dumps({"skills": [{"name": "dbt", "category": "hard"}]})
SECRET = "sk-test-SECRET"


class Recorder:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    @property
    def last(self) -> dict[str, Any]:
        return self.calls[-1]


def install(monkeypatch: pytest.MonkeyPatch, result: Any) -> Recorder:
    """Replace http.post_json; `result` is a dict to return or an exception to raise."""
    rec = Recorder()

    def fake(
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
        timeout_s: float,
        provider: str = "",
    ) -> dict[str, Any]:
        rec.calls.append(
            {
                "url": url,
                "headers": headers,
                "payload": payload,
                "timeout": timeout_s,
                "provider": provider,
            }
        )
        if isinstance(result, BaseException):
            raise result
        return result  # type: ignore[no-any-return]

    monkeypatch.setattr(http, "post_json", fake)
    return rec


def assert_error_codes(monkeypatch: pytest.MonkeyPatch, make: Any) -> None:
    """401/429/timeout from post_json propagate as ProviderError without the key."""
    for code in ("auth_failed", "rate_limited", "timeout"):
        install(monkeypatch, ProviderError(code))
        with pytest.raises(ProviderError) as exc:
            make().extract("job")
        assert exc.value.code == code
        assert SECRET not in str(exc.value)
