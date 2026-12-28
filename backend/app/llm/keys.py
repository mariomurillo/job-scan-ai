"""Read-only API key store. Keys come only from the process environment."""

import logging
from collections.abc import Mapping

from pydantic import SecretStr

from app.llm.registry import PROVIDERS

logger = logging.getLogger("resumatch.llm")

_MAX_LEN = 400


def _clean(name: str, raw: str) -> str | None:
    value = raw.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1].strip()
    if not value:
        return None
    if len(value) > _MAX_LEN or not value.isascii() or any(c in value for c in "\r\n\t\0"):
        known_names = {info.key_env for info in PROVIDERS.values() if info.key_env}
        safe_name = name if name in known_names else "unknown"
        logger.warning(
            "event=key_validation operation=llm stage=configuration outcome=invalid key_env=%s",
            safe_name,
        )
        return None
    return value


class KeyStore:
    """Built once at startup; there is no write method (restart to change keys)."""

    def __init__(self, environ: Mapping[str, str]) -> None:
        self._keys: dict[str, SecretStr] = {}
        for info in PROVIDERS.values():
            if info.key_env is None or info.key_env not in environ:
                continue
            value = _clean(info.key_env, environ[info.key_env])
            if value is not None:
                self._keys[info.id] = SecretStr(value)

    def get(self, provider: str) -> SecretStr | None:
        return self._keys.get(provider)

    def configured(self, provider: str) -> bool:
        return provider in self._keys

    def hint(self, provider: str) -> str | None:
        key = self._keys.get(provider)
        if key is None:
            return None
        value = key.get_secret_value()
        return None if len(value) < 12 else "\u2026" + value[-4:]

    def all_values(self) -> frozenset[str]:
        """Only for the log redaction filter."""
        return frozenset(k.get_secret_value() for k in self._keys.values())

    def __repr__(self) -> str:
        return f"KeyStore(configured={sorted(self._keys)})"
