"""Minimal logging: one line per request; never logs resume or job text."""

import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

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
            record.exc_info = None
            record.exc_text = None
            record.msg, record.args = msg, None
        return True


_filter = RedactFilter()
_installed = False
_request_id: ContextVar[str | None] = ContextVar("resumatch_request_id", default=None)


class UTCFormatter(logging.Formatter):
    """Format timestamps in UTC regardless of the host's local timezone."""

    def formatTime(self, record: logging.LogRecord, datefmt: str | None = None) -> str:
        if datefmt:
            return datetime.fromtimestamp(record.created, UTC).strftime(datefmt)
        return (
            datetime.fromtimestamp(record.created, UTC)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )


def current_request_id() -> str | None:
    return _request_id.get()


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
        request_id = current_request_id()
        if (
            request_id
            and (rec.name.startswith("resumatch") or rec.name.startswith("app."))
            and "request_id=" not in rec.getMessage()
        ):
            rec.msg = f"{rec.getMessage()} request_id={request_id}"
            rec.args = None
        return rec

    logging.setLogRecordFactory(make)


def configure_logging(level: str) -> None:
    normalized = level.upper()
    numeric: int = (
        getattr(logging, normalized)
        if normalized in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        else logging.INFO
    )
    logging.basicConfig(
        level=numeric,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )
    # basicConfig only configures the root logger once; update existing handlers too.
    for handler in logging.getLogger().handlers:
        handler.setFormatter(
            UTCFormatter("%(asctime)s %(levelname)s %(name)s %(message)s", "%Y-%m-%dT%H:%M:%S%z")
        )
    logger.setLevel(numeric)
    # The application middleware emits the sole HTTP summary and never includes query data.
    logging.getLogger("uvicorn.access").disabled = True
    # Third-party debug output may contain URLs, headers or bodies.
    for name in ("httpx", "httpcore", "urllib3"):
        logging.getLogger(name).setLevel(logging.WARNING)


def register_request_logging(app: FastAPI) -> None:
    @app.middleware("http")
    async def log_requests(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = uuid.uuid4().hex
        token = _request_id.set(request_id)
        start = time.perf_counter()
        status = 500
        try:
            try:
                response = await call_next(request)
            except Exception:
                response = JSONResponse(
                    {"error": {"code": "internal_error", "message": "Internal server error."}},
                    status_code=500,
                )
            status = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            duration_ms = (time.perf_counter() - start) * 1000
            route = request.scope.get("route")
            route_path = getattr(route, "path", None) or "unknown"
            # Only emit a registered route template, never a raw request path.
            if route_path != "unknown" and (
                not route_path.startswith("/")
                or "?" in route_path
                or "#" in route_path
                or re.search(r"[^a-zA-Z0-9_./{}:-]", route_path)
            ):
                route_path = "unknown"
            # FastAPI may retain the nested router path without its fixed API prefix.
            if route_path != "unknown" and request.url.path.startswith("/api/v1/"):
                if not route_path.startswith("/api/v1/"):
                    route_path = "/api/v1" + route_path
            method = request.method
            if method not in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}:
                method = "OTHER"
            if not (route_path.endswith("/health") and status < 400):
                level = logging.ERROR if status >= 500 else logging.INFO
                logger.log(
                    level,
                    "event=http_request operation=http stage=complete outcome=%s "
                    "method=%s route=%s status=%d duration_ms=%.1f",
                    "error" if status >= 500 else ("rejected" if status >= 400 else "success"),
                    method,
                    route_path,
                    status,
                    duration_ms,
                )
            _request_id.reset(token)
