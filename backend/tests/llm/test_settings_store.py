from collections.abc import Iterator

import pytest
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.session import init_db, make_engine, make_session_factory
from app.llm import get_extractor
from app.llm.keys import KeyStore
from app.llm.none import NullExtractor
from app.llm.settings_store import (
    resolve,
    save_provider_settings,
    set_active_provider,
    set_consent,
)

KEY = "RESUMATCH_{}_API_KEY"


@pytest.fixture
def db(tmp_path) -> Iterator[Session]:  # type: ignore[no-untyped-def]
    s = Settings(data_dir=tmp_path)
    engine = make_engine(s)
    init_db(engine)
    with make_session_factory(engine)() as session:
        yield session


def _settings(**kw: object) -> Settings:
    return Settings(**kw)  # type: ignore[arg-type]


def test_defaults_none(db: Session) -> None:
    r = resolve(db, _settings(), KeyStore({}))
    assert (r.provider, r.usable, r.reason) == ("none", False, None)
    assert r.source["provider"] == "default"
    assert isinstance(get_extractor(r), NullExtractor)


def test_switch_provider_without_restart(db: Session) -> None:
    keys = KeyStore({KEY.format("GEMINI"): "g" * 20, KEY.format("OPENAI"): "o" * 20})
    st = _settings()
    for p in ("gemini", "openai"):
        set_active_provider(db, p)
        set_consent(db, p, resolve(db, st, keys).base_url, True)
        r = resolve(db, st, keys)
        assert r.provider == p and r.usable and r.source["provider"] == "db"
        assert (
            r.api_key is not None
            and r.api_key.get_secret_value() == ("g" if p == "gemini" else "o") * 20
        )


def test_key_missing(db: Session) -> None:
    set_active_provider(db, "anthropic")
    r = resolve(db, _settings(), KeyStore({}))
    assert not r.usable and r.reason == "key_missing"


def test_env_beats_db_and_model_only_for_active(db: Session) -> None:
    keys = KeyStore({KEY.format("GEMINI"): "g" * 20})
    set_active_provider(db, "ollama")
    save_provider_settings(db, "gemini", model="db-model", base_url=None)
    save_provider_settings(db, "ollama", model="db-ollama", base_url="http://127.0.0.1:1")
    r = resolve(db, _settings(llm_model="env-model"), keys)
    assert (r.model, r.source["model"], r.base_url, r.source["base_url"]) == (
        "env-model", "env", "http://127.0.0.1:1", "db",
    )  # fmt: skip
    r = resolve(db, _settings(llm_provider="gemini", llm_url="http://x"), keys)
    assert r.provider == "gemini" and r.source["provider"] == "env"
    assert r.model == "db-model" and r.source["model"] == "db"
    assert r.base_url == "https://generativelanguage.googleapis.com"  # not editable
    set_active_provider(db, "gemini")
    r = resolve(db, _settings(), keys)
    assert r.model == "db-model"
    assert resolve(db, _settings(llm_provider="ollama"), keys).model == "db-ollama"


def test_consent_required_and_env_consent(db: Session) -> None:
    keys = KeyStore({KEY.format("OPENAI"): "o" * 20})
    set_active_provider(db, "openai")
    r = resolve(db, _settings(), keys)
    assert not r.usable and r.reason == "consent_required" and r.is_remote
    r = resolve(db, _settings(llm_provider="openai"), keys)
    assert r.reason == "consent_required"
    assert resolve(db, _settings(llm_provider="openai", llm_remote_consent=True), keys).usable
    assert resolve(db, _settings(llm_provider="openai", llm_allow_remote=True), keys).usable


def test_local_ollama_needs_no_consent(db: Session) -> None:
    set_active_provider(db, "ollama")
    save_provider_settings(db, "ollama", model=None, base_url="http://host.docker.internal:11434")
    r = resolve(db, _settings(), KeyStore({}))
    assert not r.is_remote and r.usable and r.consent
    save_provider_settings(db, "ollama", model=None, base_url="http://192.168.1.10:11434")
    r = resolve(db, _settings(), KeyStore({}))
    assert r.is_remote and r.reason == "consent_required"


def test_consent_revoked_on_host_change(db: Session) -> None:
    set_active_provider(db, "openai_compatible")
    keys = KeyStore({})
    save_provider_settings(db, "openai_compatible", model="m", base_url="https://a.example.com/v1")
    set_consent(db, "openai_compatible", "https://a.example.com/v1", True)
    assert resolve(db, _settings(), keys).consent
    save_provider_settings(db, "openai_compatible", model="m", base_url="https://b.example.com/v1")
    assert not resolve(db, _settings(), keys).consent


def test_azure_url_required_and_extra(db: Session) -> None:
    keys = KeyStore({KEY.format("AZURE_OPENAI"): "a" * 20})
    set_active_provider(db, "azure_openai")
    assert resolve(db, _settings(), keys).reason == "url_required"
    save_provider_settings(
        db, "azure_openai", model="dep", base_url="https://x.openai.azure.com",
        extra={"api_version": "2024-10-21", "bogus": "z"},
    )  # fmt: skip
    r = resolve(db, _settings(), keys)
    assert r.extra == {"api_version": "2024-10-21"} and r.reason == "consent_required"


def test_model_required(db: Session) -> None:
    keys = KeyStore({KEY.format("OPENROUTER"): "r" * 20})
    set_active_provider(db, "openrouter")
    assert resolve(db, _settings(), keys).reason == "model_required"


def test_unknown_provider_is_null(db: Session) -> None:
    r = resolve(db, _settings(llm_provider="bogus"), KeyStore({}))
    assert not r.usable and isinstance(get_extractor(r), NullExtractor)


def test_no_secret_in_repr_or_dump_or_db(db: Session, tmp_path) -> None:  # type: ignore[no-untyped-def]
    secret = "sk-SUPERSECRET-0123456789"
    keys = KeyStore({KEY.format("OPENAI"): secret})
    set_active_provider(db, "openai")
    set_consent(db, "openai", "https://api.openai.com/v1", True)
    r = resolve(db, _settings(), keys)
    assert r.api_key is not None
    for text in (repr(r), r.model_dump_json(), repr(keys), repr(_settings())):
        assert secret not in text
    db.close()
    assert all(secret.encode() not in f.read_bytes() for f in tmp_path.rglob("*") if f.is_file())


def test_empty_env_is_unset() -> None:
    s = _settings(llm_provider="", llm_model=" ", llm_url="")
    assert s.llm_provider is None and s.llm_model is None and s.llm_url is None


def test_get_extractor_builds_adapter_and_survives_bad_config(
    db: Session, caplog: pytest.LogCaptureFixture
) -> None:
    secret = "sk-SECRETSECRET-0123456789"
    keys = KeyStore({KEY.format("OPENAI"): secret})
    set_active_provider(db, "openai")
    set_consent(db, "openai", "https://api.openai.com/v1", True)
    r = resolve(db, _settings(), keys)
    assert get_extractor(r).name == "openai"
    bad = r.model_copy(update={"model": "bad model!"})
    with caplog.at_level("WARNING", logger="resumatch.llm"):
        assert isinstance(get_extractor(bad), NullExtractor)
    assert secret not in caplog.text
