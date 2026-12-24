import importlib.machinery
import importlib.util
import io
import os
import stat
from pathlib import Path

import pytest

from app.llm.registry import PROVIDERS as REGISTRY

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "configure-llm"
MARK = "sk-MARKER1234567890abcd"


def load():
    loader = importlib.machinery.SourceFileLoader("configure_llm", str(SCRIPT))
    spec = importlib.util.spec_from_loader("configure_llm", loader)
    assert spec
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


@pytest.fixture
def cli(monkeypatch):
    mod = load()
    monkeypatch.setattr(mod.sys, "stdin", type("T", (io.StringIO,), {"isatty": lambda s: True})())
    monkeypatch.setattr(mod.getpass, "getpass", lambda *_a, **_k: MARK)
    monkeypatch.setattr(mod, "ask", lambda *_a, **_k: "n")
    monkeypatch.setattr(mod, "check_target", lambda p: _no_git_check(mod, p))
    return mod


def _no_git_check(mod, p):
    if os.path.islink(p):
        raise mod.CliError("symbolic link")


def env(tmp_path, content=None, example="A=1\n# c\nRESUMATCH_LOG_LEVEL=INFO\n"):
    (tmp_path / ".env.example").write_text(example)
    p = tmp_path / ".env"
    if content is not None:
        p.write_text(content)
    return p


def run(cli, p, *args):
    return cli.main(["--env-file", str(p), *args])


def test_create_from_example(cli, tmp_path, capsys):
    p = env(tmp_path)
    assert run(cli, p, "--provider", "gemini") == 0
    expected = "A=1\n# c\nRESUMATCH_LOG_LEVEL=INFO\n"
    assert p.read_text() == expected + f"RESUMATCH_GEMINI_API_KEY={MARK}\n"
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    out = capsys.readouterr()
    assert MARK not in out.out + out.err


def test_update_add_remove_preserve(cli, tmp_path):
    p = env(tmp_path, "A=1\nRESUMATCH_GEMINI_API_KEY=old12345\n# x\nB=2")
    os.chmod(p, 0o644)
    answers = iter(["y", "n"])  # replace existing key; do not pin active provider
    cli.ask = lambda *_a, **_k: next(answers)
    assert run(cli, p, "--provider", "gemini") == 0
    assert p.read_text() == f"A=1\nRESUMATCH_GEMINI_API_KEY={MARK}\n# x\nB=2"
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    cli.ask = lambda *_a, **_k: "n"
    assert run(cli, p, "--provider", "openai") == 0
    assert p.read_text().endswith(f"B=2\nRESUMATCH_OPENAI_API_KEY={MARK}\n")
    assert run(cli, p, "--remove", "--provider", "openai") == 0
    assert run(cli, p, "--remove", "--provider", "gemini") == 0
    assert p.read_text() == "A=1\n# x\nB=2\n"


@pytest.mark.parametrize("bad", ["has space1234", "quo'te12345", "hash#12345678", "short"])
def test_bad_key_rejected_without_echo(cli, tmp_path, capsys, monkeypatch, bad):
    p = env(tmp_path)
    monkeypatch.setattr(cli.getpass, "getpass", lambda *_a, **_k: bad)
    assert run(cli, p, "--provider", "gemini") == 2
    out = capsys.readouterr()
    assert bad not in out.out + out.err
    assert not p.exists()


def test_positional_arg_error_without_echo(cli, tmp_path, capsys):
    assert cli.main(["--env-file", str(tmp_path / ".env"), MARK]) == 2
    out = capsys.readouterr()
    assert MARK not in out.out + out.err


def test_symlink_refused(cli, tmp_path):
    target = tmp_path / "real"
    target.write_text("A=1\n")
    p = tmp_path / ".env"
    p.symlink_to(target)
    assert run(cli, p, "--provider", "gemini") == 2
    assert target.read_text() == "A=1\n"


def test_no_tty_needs_stdin_flag(cli, tmp_path, monkeypatch, capsys):
    p = env(tmp_path)
    monkeypatch.setattr(cli.sys, "stdin", io.StringIO(MARK + "\n"))
    assert run(cli, p, "--provider", "gemini") == 2
    assert "--stdin" in capsys.readouterr().err
    monkeypatch.setattr(cli.sys, "stdin", io.StringIO(MARK + "\n"))
    assert run(cli, p, "--provider", "gemini", "--stdin") == 0
    assert f"RESUMATCH_GEMINI_API_KEY={MARK}" in p.read_text()


def test_status_never_shows_values(cli, tmp_path, capsys):
    p = env(tmp_path, f"RESUMATCH_GEMINI_API_KEY={MARK}\n")
    assert run(cli, p, "--status") == 0
    out = capsys.readouterr().out
    assert MARK not in out
    assert "yes" in out
    assert "WARNING" in out  # mode 644 / not gitignored in tmp dir


def test_ollama_needs_no_key(cli, tmp_path):
    p = env(tmp_path)
    assert run(cli, p, "--provider", "ollama") == 0
    assert not p.exists()


def test_table_matches_registry():
    mod = load()
    mine = {r[0]: r for r in mod.PROVIDERS}
    keyed = {pid: p for pid, p in REGISTRY.items() if pid != "none"}
    assert set(mine) == set(keyed)
    for pid, p in keyed.items():
        assert mine[pid][2] == p.key_env
        assert mine[pid][3] == p.default_model
        assert mine[pid][4] == p.key_help_url
        assert mine[pid][1] == p.label
