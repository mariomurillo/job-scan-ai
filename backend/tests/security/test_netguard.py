import socket
from typing import Any

import pytest

from app.llm.errors import ProviderError
from app.llm.netguard import guard_url, is_local_host


def _addr(ip: str) -> Any:
    def fake(host: str, *a: Any, **k: Any) -> list[Any]:
        fam = socket.AF_INET6 if ":" in ip else socket.AF_INET
        return [(fam, socket.SOCK_STREAM, 6, "", (ip, 0))]

    return fake


@pytest.mark.parametrize(
    "host,local",
    [
        ("localhost", True),
        ("127.0.0.1", True),
        ("::1", True),
        ("HOST.DOCKER.INTERNAL", True),
        ("host.docker.internal.evil.com", False),
        ("x.docker.internal", False),
        ("gateway.docker.internal", False),
        ("192.168.1.10", False),
        ("example.com", False),
    ],
)
def test_is_local_host(host: str, local: bool) -> None:
    assert is_local_host(host) is local


@pytest.mark.parametrize(
    "url,provider",
    [
        ("http://169.254.169.254/", "ollama"),
        ("http://[fe80::1]/", "ollama"),
        ("http://[::ffff:169.254.169.254]/", "ollama"),
        ("https://user:pw@api.openai.com/v1", "openai"),
        ("ftp://x", "openai_compatible"),
        ("http://example.com", "openai_compatible"),
        ("https://api.openai.com/v1?x=1", "openai"),
        ("https://api.openai.com/v1#f", "openai"),
        ("https://evil.example", "azure_openai"),
        ("http://x.openai.azure.com", "azure_openai"),
        ("https://evil.example/v1", "openai"),
        ("https://metadata.google.internal/", "openai_compatible"),
        ("https://x.docker.internal/", "openai_compatible"),
        ("https://example.com/" + "a" * 300, "openai_compatible"),
    ],
)
def test_blocked(url: str, provider: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _addr("8.8.8.8"))
    with pytest.raises(ProviderError) as e:
        guard_url(url, provider)
    assert e.value.code == "blocked_url"


def test_name_resolving_to_link_local(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _addr("169.254.169.254"))
    with pytest.raises(ProviderError):
        guard_url("https://sneaky.example.com/v1", "openai_compatible")


def test_name_resolving_to_private_blocked_for_remote_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _addr("10.0.0.5"))
    with pytest.raises(ProviderError):
        guard_url("https://api.openai.com/v1", "openai")
    guard_url("https://my.lan.example/v1", "openai_compatible")


@pytest.mark.parametrize(
    "url,provider",
    [
        ("http://127.0.0.1:11434", "ollama"),
        ("http://host.docker.internal:11434", "ollama"),
        ("http://192.168.1.10:11434", "ollama"),
        ("https://x.openai.azure.com/openai/v1/chat/completions", "azure_openai"),
        (
            "https://x.openai.azure.com/openai/deployments/d/chat?api-version=2024-10-21",
            "azure_openai",
        ),
    ],
)
def test_allowed(url: str, provider: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _addr("8.8.8.8"))
    guard_url(url, provider)
