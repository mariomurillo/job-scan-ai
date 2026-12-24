import logging

import pytest

from app.llm.keys import KeyStore


def test_defined_empty_and_quoted() -> None:
    ks = KeyStore(
        {
            "RESUMATCH_GEMINI_API_KEY": "  abcdefghijklmnop  ",
            "RESUMATCH_OPENAI_API_KEY": "   ",
            "RESUMATCH_ANTHROPIC_API_KEY": '"quoted-key-123456"',
            "OTHER": "ignored-value",
        }
    )
    assert ks.configured("gemini") and ks.get("gemini").get_secret_value() == "abcdefghijklmnop"  # type: ignore[union-attr]
    assert not ks.configured("openai") and ks.get("openai") is None
    assert ks.get("anthropic").get_secret_value() == "quoted-key-123456"  # type: ignore[union-attr]
    assert ks.get("ollama") is None
    assert ks.all_values() == {"abcdefghijklmnop", "quoted-key-123456"}


def test_invalid_values_ignored_with_warning_without_value(
    caplog: pytest.LogCaptureFixture,
) -> None:
    bad = "line1\nSECRETVALUE"
    with caplog.at_level(logging.WARNING, logger="resumatch.llm"):
        ks = KeyStore(
            {
                "RESUMATCH_GEMINI_API_KEY": bad,
                "RESUMATCH_OPENAI_API_KEY": "x" * 401,
                "RESUMATCH_GROQ_API_KEY": "clave-ñ-12345678",
            }
        )
    assert not any(ks.configured(p) for p in ("gemini", "openai", "groq"))
    assert "RESUMATCH_GEMINI_API_KEY" in caplog.text
    assert "SECRETVALUE" not in caplog.text


def test_hint() -> None:
    ks = KeyStore(
        {"RESUMATCH_GEMINI_API_KEY": "12345678", "RESUMATCH_OPENAI_API_KEY": "k" * 36 + "WXYZ"}
    )
    assert ks.hint("gemini") is None
    assert ks.hint("openai") == "\u2026WXYZ"
    assert ks.hint("mistral") is None


def test_repr_has_no_key_and_no_write_api() -> None:
    ks = KeyStore({"RESUMATCH_GEMINI_API_KEY": "supersecretvalue123"})
    assert "supersecretvalue123" not in repr(ks)
    assert not hasattr(ks, "set") and not hasattr(ks, "put")
