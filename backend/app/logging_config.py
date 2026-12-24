"""Minimal logging: one line per request; never logs resume or job text."""

import logging
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI, Request, Response

logger = logging.getLogger("resumatch")


_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"gsk_[A-Za-z0-9]{20,}"),
    re.compile(r"xai-[A-Za-z0-9]{20,}"),
    re.compile(r"Bearer \S+"),
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"),
    re.compile(
        r"(?<![\w.:-])\+?\(?\d{2,4}\)?[\s.-]\d{3,4}[\s.-]\d{3,4}(?:[\s.-]\d{2,4})?(?![\w.:-])"
    ),
    re.compile(r"(?<![\w.:-])\+?\d{10,15}(?![\w.:-])"),
    re.compile(r"(?i)(x-api-key|api-key|x-goog-api-key): \S+"),
]


class RedactFilter(logging.Filter):
    """Replace secrets (env key values and well-known key shapes) with [REDACTED]."""

    def __init__(self, secrets: Callable[[], frozenset[str]] | None = None) -> None:
        super().__init__()
        self._secrets = secrets

    def redact(self, text: str) -> str:
        for value in self._secrets() if self._secrets else ():
            if value:
                text = text.replace(value, "[REDACTED]")
        for pat in _PATTERNS:
            text = pat.sub("[REDACTED]", text)
        return text

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple) and record.args and isinstance(record.msg, str):
            # Keep the args structure: uvicorn's access formatter unpacks record.args.
            record.msg = self.redact(record.msg)
            record.args = tuple(self.redact(a) if isinstance(a, str) else a for a in record.args)
            msg = self.redact(record.getMessage())
        else:
            msg = self.redact(record.getMessage())
            record.msg, record.args = msg, None
        if record.exc_info:
            msg += "\n" + self.redact(logging.Formatter().formatException(record.exc_info))
            record.exc_info = None
            record.exc_text = None
            record.msg, record.args = msg, None
        return True


_filter = RedactFilter()
_installed = False


def install_redaction(secrets: Callable[[], frozenset[str]] | None = None) -> None:
    """Redact every LogRecord at creation (works for any handler); idempotent."""
    global _installed
    _filter._secrets = secrets
    if _installed:
        return
    _installed = True
    old = logging.getLogRecordFactory()

    def make(*a: Any, **k: Any) -> logging.LogRecord:
        rec = old(*a, **k)
        _filter.filter(rec)
        return rec

    logging.setLogRecordFactory(make)


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))


def register_request_logging(app: FastAPI) -> None:
    @app.middleware("http")
    async def log_requests(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            ms = (time.perf_counter() - start) * 1000
            logger.info("%s %s %s %.1fms", request.method, request.url.path, status, ms)
