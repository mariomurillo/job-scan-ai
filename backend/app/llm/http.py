"""Single network seam for providers: tests replace `post_json` (or `_open`)."""

import importlib
import json
import time
import urllib.error
import urllib.request
from typing import Any

from app.llm.errors import SAFE_PROVIDER_CODES, ProviderError, code_for_status

MAX_RESPONSE_BYTES = 1_000_000
RETRY_DELAY_S = 0.5
_RETRYABLE = {"provider_unavailable", "unreachable"}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _guard(url: str, provider: str) -> None:
    """Apply the 13c SSRF guard when available (netguard is added by plan 13c)."""
    try:
        netguard = importlib.import_module("app.llm.netguard")
    except ImportError:
        return
    netguard.guard_url(url, provider)


def _open(
    req: urllib.request.Request,
    timeout_s: float,
    max_bytes: int = MAX_RESPONSE_BYTES,
) -> tuple[int, bytes]:
    """Perform one request; returns (status, body capped at max_bytes + 1)."""
    opener = urllib.request.build_opener(_NoRedirect, urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout_s) as resp:
            return resp.status, resp.read(max_bytes + 1)
    except urllib.error.HTTPError as exc:
        body = exc.read(4096)
        exc.close()
        return exc.code, body


def _safe_provider_code(body: bytes) -> str | None:
    """Return an allowlisted structured provider error code, or None."""
    if not body:
        return None
    try:
        data = json.loads(body)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    err = data.get("error")
    if not isinstance(err, dict):
        return None
    for key in ("code", "type"):
        value = err.get(key)
        if isinstance(value, str) and value in SAFE_PROVIDER_CODES:
            return value
    return None


def _attempt(
    req: urllib.request.Request,
    timeout_s: float,
    max_bytes: int = MAX_RESPONSE_BYTES,
) -> dict[str, Any]:
    try:
        if max_bytes == MAX_RESPONSE_BYTES:
            status, body = _open(req, timeout_s)
        else:
            status, body = _open(req, timeout_s, max_bytes=max_bytes)
    except TimeoutError as exc:
        raise ProviderError("timeout") from exc
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise ProviderError("timeout") from exc
        raise ProviderError("unreachable") from exc
    except OSError as exc:
        raise ProviderError("unreachable") from exc
    if 300 <= status < 400:
        raise ProviderError("invalid_response")
    if status >= 400:
        raise ProviderError(
            code_for_status(status),
            http_status=status,
            provider_code=_safe_provider_code(body),
        )
    if len(body) > max_bytes:
        raise ProviderError("invalid_response")
    try:
        data = json.loads(body)
    except ValueError as exc:
        raise ProviderError("invalid_response") from exc
    if not isinstance(data, dict):
        raise ProviderError("invalid_response")
    return data


def post_json(
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout_s: float,
    provider: str = "",
) -> dict[str, Any]:
    """POST JSON and return the decoded object. `timeout_s` is the total budget.

    One retry after 0.5 s, only for provider_unavailable/unreachable and only
    if the budget allows it. Errors never carry the URL, headers or body.
    """
    _guard(url, provider)
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    deadline = time.monotonic() + timeout_s
    try:
        return _attempt(req, max(timeout_s, 0.1))
    except ProviderError as exc:
        remaining = deadline - time.monotonic() - RETRY_DELAY_S
        if exc.code not in _RETRYABLE or remaining <= 0.5:
            raise
    time.sleep(RETRY_DELAY_S)
    return _attempt(req, max(deadline - time.monotonic(), 0.1))


def get_json(
    url: str,
    headers: dict[str, str],
    timeout_s: float,
    provider: str = "",
    max_bytes: int = 4_000_000,
) -> dict[str, Any]:
    """GET JSON and return the decoded object. Shares SSRF guard and no-redirect policy."""
    _guard(url, provider)
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/json", **headers},
        method="GET",
    )
    return _attempt(req, max(timeout_s, 0.1), max_bytes=max_bytes)
