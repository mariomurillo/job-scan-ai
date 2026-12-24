"""SSRF guard and locality rule for provider URLs (plan 13c).

`guard_url` raises ProviderError("blocked_url") with a fixed message: never the URL.
"""

import ipaddress
import re
import socket
from urllib.parse import urlsplit

from app.llm.errors import ProviderError
from app.llm.registry import get_provider

MAX_URL_LEN = 300
DOCKER_HOST = "host.docker.internal"
_AZURE_SUFFIXES = (".openai.azure.com", ".services.ai.azure.com", ".cognitiveservices.azure.com")
_BY_HOST = {"ollama", "openai_compatible"}
_METADATA_NAMES = {"metadata", "instance-data", "metadata.google.internal"}
_RFC1918 = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
_AZURE_QUERY = re.compile(r"^api-version=[0-9A-Za-z.-]{1,30}$")

IP = ipaddress.IPv4Address | ipaddress.IPv6Address


def _blocked() -> ProviderError:
    return ProviderError("blocked_url")


def _norm(host: str) -> str:
    return host.strip().lower().strip("[]").rstrip(".")


def _literal(host: str) -> IP | None:
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def _unmap(ip: IP) -> IP:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def is_local_host(host: str) -> bool:
    """Loopback or exactly host.docker.internal. LAN IPs and lookalikes are remote."""
    host = _norm(host)
    if host in ("localhost", DOCKER_HOST):
        return True
    ip = _literal(host)
    return ip is not None and _unmap(ip).is_loopback


def _is_rfc1918(ip: IP) -> bool:
    ip = _unmap(ip)
    return isinstance(ip, ipaddress.IPv4Address) and any(ip in n for n in _RFC1918)


def _never_ok(ip: IP) -> bool:
    ip = _unmap(ip)
    return ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved


def _check_addresses(host: str, ips: list[IP], provider: str) -> None:
    for raw in ips:
        ip = _unmap(raw)
        if _never_ok(ip):
            raise _blocked()
        if host == DOCKER_HOST or provider in _BY_HOST:
            continue  # local / LAN targets are an explicit choice for these
        if not ip.is_global:
            raise _blocked()


def _resolve(host: str) -> list[IP]:
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError:
        return []  # unresolvable is not a block; the connection will fail as unreachable
    out: list[IP] = []
    for info in infos:
        try:
            out.append(ipaddress.ip_address(str(info[4][0]).split("%")[0]))
        except ValueError:
            continue
    return out


def _check_syntax(url: str, provider: str) -> tuple[str, str]:
    if not isinstance(url, str) or not url or len(url) > MAX_URL_LEN:
        raise _blocked()
    if any(c.isspace() or ord(c) < 32 for c in url):
        raise _blocked()
    try:
        parts = urlsplit(url)
        host = _norm(parts.hostname or "")
        parts.port  # noqa: B018 - raises ValueError on a bad port
    except ValueError as exc:
        raise _blocked() from exc
    if parts.scheme not in ("http", "https") or not host:
        raise _blocked()
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise _blocked()
    if parts.fragment or "#" in url:
        raise _blocked()
    if parts.query and not (provider == "azure_openai" and _AZURE_QUERY.fullmatch(parts.query)):
        raise _blocked()
    return parts.scheme, host


def _check_scheme(scheme: str, host: str, provider: str) -> None:
    if scheme == "https" or is_local_host(host):
        return
    ip = _literal(host)
    if provider in _BY_HOST and ip is not None and _is_rfc1918(ip):
        return
    raise _blocked()


def _check_provider_host(host: str, provider: str) -> None:
    info = get_provider(provider)
    if provider == "azure_openai":
        if not host.endswith(_AZURE_SUFFIXES):
            raise _blocked()
        return
    if info is not None and not info.base_url_editable and info.default_base_url:
        expected = _norm(urlsplit(info.default_base_url).hostname or "")
        if host != expected:
            raise _blocked()


def guard_url(url: str, provider: str, *, resolve_dns: bool = True) -> None:
    """Raise ProviderError('blocked_url') if the URL must not be called or saved."""
    scheme, host = _check_syntax(url, provider)
    if provider == "azure_openai" and scheme != "https":
        raise _blocked()
    _check_scheme(scheme, host, provider)
    _check_provider_host(host, provider)
    if host in _METADATA_NAMES or (host.endswith(".internal") and host != DOCKER_HOST):
        raise _blocked()
    literal = _literal(host)
    if literal is not None:
        _check_addresses(host, [literal], provider)
    elif resolve_dns:
        _check_addresses(host, _resolve(host), provider)
