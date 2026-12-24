import urllib.error
import urllib.request
from typing import Any

import pytest

from app.llm import errors, http
from app.llm.errors import ProviderError


def _script(monkeypatch: pytest.MonkeyPatch, steps: list[Any]) -> list[urllib.request.Request]:
    reqs: list[urllib.request.Request] = []
    it = iter(steps)

    def fake_open(req: urllib.request.Request, timeout_s: float) -> tuple[int, bytes]:
        reqs.append(req)
        step = next(it)
        if isinstance(step, BaseException):
            raise step
        return step

    monkeypatch.setattr(http, "_open", fake_open)
    monkeypatch.setattr(http.time, "sleep", lambda s: None)
    return reqs


def _call(timeout: float = 20.0) -> dict[str, Any]:
    return http.post_json("https://x.test/v1", {"x-api-key": "SECRET"}, {"a": 1}, timeout)


@pytest.mark.parametrize(
    ("status", "code"),
    [(401, "auth_failed"), (403, "auth_failed"), (404, "model_not_found"),
     (429, "rate_limited"), (400, "bad_request"), (422, "bad_request"),
     (302, "invalid_response")],
)  # fmt: skip
def test_status_mapping(monkeypatch: pytest.MonkeyPatch, status: int, code: str) -> None:
    _script(monkeypatch, [(status, b"secret body SECRET")])
    with pytest.raises(ProviderError) as e:
        _call()
    assert e.value.code == code
    assert "SECRET" not in str(e.value) and "x.test" not in str(e.value)


def test_timeout_and_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    _script(monkeypatch, [TimeoutError()])
    with pytest.raises(ProviderError) as e:
        _call()
    assert e.value.code == "timeout"
    _script(monkeypatch, [urllib.error.URLError("dns"), urllib.error.URLError("dns")])
    with pytest.raises(ProviderError) as e2:
        _call()
    assert e2.value.code == "unreachable"


def test_retry_once_on_5xx(monkeypatch: pytest.MonkeyPatch) -> None:
    reqs = _script(monkeypatch, [(500, b""), (200, b'{"ok": true}')])
    assert _call() == {"ok": True}
    assert len(reqs) == 2
    reqs = _script(monkeypatch, [(503, b""), (500, b"")])
    with pytest.raises(ProviderError) as e:
        _call()
    assert e.value.code == "provider_unavailable" and len(reqs) == 2


def test_no_retry_without_budget_or_for_other_codes(monkeypatch: pytest.MonkeyPatch) -> None:
    reqs = _script(monkeypatch, [(500, b"")])
    with pytest.raises(ProviderError):
        _call(timeout=0.6)
    assert len(reqs) == 1
    reqs = _script(monkeypatch, [(429, b"")])
    with pytest.raises(ProviderError):
        _call()
    assert len(reqs) == 1


def test_invalid_bodies(monkeypatch: pytest.MonkeyPatch) -> None:
    for step in [(200, b"not json"), (200, b"[1]"), (200, b"x" * (http.MAX_RESPONSE_BYTES + 1))]:
        _script(monkeypatch, [step])
        with pytest.raises(ProviderError) as e:
            _call()
        assert e.value.code == "invalid_response"


def test_request_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    reqs = _script(monkeypatch, [(200, b"{}")])
    _call()
    assert reqs[0].get_method() == "POST"
    assert reqs[0].get_header("X-api-key") == "SECRET"
    assert reqs[0].get_header("Content-type") == "application/json"


def test_redirect_handler_refuses() -> None:
    h = http._NoRedirect()
    req = urllib.request.Request("https://x.test")
    assert h.redirect_request(req, None, 302, "Found", {}, "https://y.test") is None


def test_error_codes_have_messages() -> None:
    assert errors.budget_for(True) == 8.0 and errors.budget_for(False) == 20.0
    with pytest.raises(ValueError):
        ProviderError("nope")
    for code, msg in errors.MESSAGES.items():
        assert ProviderError(code).message == msg
