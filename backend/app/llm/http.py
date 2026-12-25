"""Single network seam for providers: tests replace `post_json` (or `_open`)."""

import importlib
import json
import time
import urllib.error
import urllib.request
from typing import Any

from app.llm.errors import ProviderError, code_for_status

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


def _open(req: urllib.request.Request, timeout_s: float) -> tuple[int, bytes]:
    """Perform one request; returns (status, body capped at MAX_RESPONSE_BYTES + 1)."""
    opener = urllib.request.build_opener(_NoRedirect, urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout_s) as resp:
            return resp.status, resp.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        exc.close()
        return exc.code, b""


def _attempt(req: urllib.request.Request, timeout_s: float) -> dict[str, Any]:
    import logging
    logger = logging.getLogger("resumatch.llm.debug")
    try:
        status, body = _open(req, timeout_s)
        logger.debug(f"[LLM DEBUG] HTTP response status: {status}, body length: {len(body)}")
        if len(body) > 0 and len(body) < 200:
            logger.debug(f"[LLM DEBUG] Short response body: {body}")
    except TimeoutError as exc:
        logger.error(f"[LLM DEBUG] HTTP timeout: {exc}")
        raise ProviderError("timeout") from exc
    except urllib.error.URLError as exc:
        logger.error(f"[LLM DEBUG] HTTP URLError: {exc}")
        if isinstance(exc.reason, TimeoutError):
            raise ProviderError("timeout") from exc
        raise ProviderError("unreachable") from exc
    except OSError as exc:
        logger.error(f"[LLM DEBUG] HTTP OS error: {exc}")
        raise ProviderError("unreachable") from exc
    if 300 <= status < 400:
        logger.warning(f"[LLM DEBUG] HTTP redirect status: {status}")
        raise ProviderError("invalid_response")
    if status >= 400:
        logger.warning(f"[LLM DEBUG] HTTP error status: {status}")
        raise ProviderError(code_for_status(status))
    if len(body) > MAX_RESPONSE_BYTES:
        logger.warning(f"[LLM DEBUG] Response too large: {len(body)} bytes")
        raise ProviderError("invalid_response")
    try:
        data = json.loads(body)
        logger.debug(f"[LLM DEBUG] JSON parsed successfully, keys: {list(data.keys()) if isinstance(data, dict) else 'Not a dict'}")
        return data
    except ValueError as exc:
        logger.error(f"[LLM DEBUG] JSON parse error. Body preview: {body[:200] if body else 'Empty body'}. Error: {exc}")
        raise ProviderError("invalid_response") from exc
    if not isinstance(data, dict):
        logger.error(f"[LLM DEBUG] Response is not a dict: {type(data)}")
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
