"""Request protections for the settings API: Host/Origin checks, local client, rate limit."""

import ipaddress
import os
import time
from collections import deque

from fastapi import Request

from app.errors import AppError

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "backend"}
_DOCKER_NET = ipaddress.ip_network("172.16.0.0/12")


def _host_only(host_header: str) -> str:
    h = host_header.strip().lower()
    if h.startswith("["):
        return h[1 : h.find("]")] if "]" in h else h
    return h.rsplit(":", 1)[0] if h.count(":") == 1 else h


def _allowed_hosts() -> set[str]:
    extra = {h.strip().lower() for h in os.environ.get("RESUMATCH_ALLOWED_HOSTS", "").split(",")}
    return _LOCAL_HOSTS | {h for h in extra if h}


def is_local_client(host: str | None) -> bool:
    if host in ("testclient", "localhost"):
        return True  # Starlette TestClient
    try:
        ip = ipaddress.ip_address(host or "")
    except ValueError:
        return False
    return ip.is_loopback or ip in _DOCKER_NET


def require_local_origin(request: Request) -> None:
    """Dependency for the whole /settings/llm router."""
    host_header = request.headers.get("host", "")
    if _host_only(host_header) not in _allowed_hosts():
        raise AppError("forbidden_host", "Host not allowed.", 403)
    if request.method not in ("PUT", "POST"):
        return
    origin = request.headers.get("origin")
    if origin:
        allowed = set(request.app.state.settings.cors_origins)
        same = origin.split("://", 1)[-1].lower() == host_header.strip().lower()
        if origin not in allowed and not same:
            raise AppError("forbidden_origin", "Origin not allowed.", 403)
    if request.headers.get("sec-fetch-site", "").lower() == "cross-site":
        raise AppError("forbidden_origin", "Origin not allowed.", 403)
    ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if request.method == "PUT" and ctype != "application/json":
        raise AppError("unsupported_media_type", "Content-Type must be application/json.", 415)


def require_local_client(request: Request) -> None:
    """For PUT and /test: the peer must be loopback or the Docker network."""
    client = request.client.host if request.client else None
    if not is_local_client(client):
        raise AppError("non_local_client", "Settings can only be changed locally.", 403)


def bound_local(request: Request) -> bool:
    client = request.client.host if request.client else None
    return is_local_client(client)


class RateLimiter:
    def __init__(self, limit: int, window_s: float = 60.0) -> None:
        self.limit = limit
        self.window_s = window_s
        self._hits: deque[float] = deque()

    def check(self) -> None:
        now = time.monotonic()
        while self._hits and now - self._hits[0] > self.window_s:
            self._hits.popleft()
        if len(self._hits) >= self.limit:
            raise AppError("rate_limited", "Too many test calls; wait a minute.", 429)
        self._hits.append(now)
