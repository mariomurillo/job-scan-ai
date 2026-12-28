"""Unit tests for scripts/verify_ci.py (exit codes 0/1/2, compact output, frontmatter parsing)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "scripts" / "verify_ci.py"


def _load_verify_ci() -> ModuleType:
    spec = importlib.util.spec_from_file_location("verify_ci_mod", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["verify_ci_mod"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_parse_spec_frontmatter(tmp_path: Path) -> None:
    mod = _load_verify_ci()
    spec_file = tmp_path / "sample-spec.md"
    spec_file.write_text(
        "---\n"
        "status: proposed\n"
        "scope: backend\n"
        "ci_pipelines:\n"
        "  - backend\n"
        "ci_test_targets:\n"
        "  - backend/tests/test_logging.py\n"
        "requires_docker_smoke: false\n"
        "---\n\n# Sample\n",
        encoding="utf-8",
    )
    pipeline, targets = mod.parse_spec_frontmatter(spec_file)
    assert pipeline == "backend"
    assert targets == ["backend/tests/test_logging.py"]

    docker_spec = tmp_path / "docker-spec.md"
    docker_spec.write_text(
        "---\nci_pipelines:\n  - backend\nrequires_docker_smoke: true\n---\n",
        encoding="utf-8",
    )
    pipeline2, _ = mod.parse_spec_frontmatter(docker_spec)
    assert pipeline2 == "fullstack-docker"


def test_detect_pipeline_from_git(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _load_verify_ci()
    monkeypatch.setattr(mod, "_git", lambda *a: (0, " M .agents/README.md\n?? context.md"))
    assert mod.detect_pipeline_from_git() == "docs"

    monkeypatch.setattr(mod, "_git", lambda *a: (0, " M backend/app/config.py"))
    assert mod.detect_pipeline_from_git() == "backend"

    monkeypatch.setattr(mod, "_git", lambda *a: (0, " M frontend/src/main.tsx"))
    assert mod.detect_pipeline_from_git() == "frontend"

    monkeypatch.setattr(mod, "_git", lambda *a: (0, " M docker-compose.yml"))
    assert mod.detect_pipeline_from_git() == "fullstack-docker"


def test_run_local_exit_codes_and_compact_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = _load_verify_ci()
    monkeypatch.setattr(mod, "LOG_ROOT", tmp_path / ".ci-logs")
    monkeypatch.setattr(mod, "_git", lambda *a: (0, "abc1234"))

    # Case 0: pass
    monkeypatch.setattr(
        mod,
        "build_local_steps",
        lambda *a: [mod.StepSpec("ok-step", [sys.executable, "-c", "print('hello')"], REPO_ROOT)],
    )
    rc0, payload0 = mod.run_local("docs", [], False, False, 30)
    assert rc0 == 0
    assert payload0["status"] == "pass"
    assert len(mod.format_text(payload0).encode("utf-8")) <= 2048

    # Case 1: failure with huge noisy stdout -> bounded compact output
    noisy = "print('x' * 200)\n" * 40 + "print('AssertionError: boom'); import sys; sys.exit(1)"
    monkeypatch.setattr(
        mod,
        "build_local_steps",
        lambda *a: [
            mod.StepSpec("fail-step", [sys.executable, "-c", noisy], REPO_ROOT),
            mod.StepSpec("after-step", [sys.executable, "-c", "print('ran')"], REPO_ROOT),
        ],
    )
    rc1, payload1 = mod.run_local("backend", [], False, False, 30)
    assert rc1 == 1
    assert payload1["status"] == "fail"
    assert len(payload1["steps"]) == 2  # keep-going ran both steps
    assert "AssertionError: boom" in payload1["steps"][0]["excerpt"]
    text1 = mod.format_text(payload1)
    assert len(text1.encode("utf-8")) <= 2048
    assert len(json.dumps(payload1).encode("utf-8")) <= 2500

    # Fail-fast stops after first failure
    rc_ff, payload_ff = mod.run_local("backend", [], True, False, 30)
    assert rc_ff == 1
    assert len(payload_ff["steps"]) == 1

    # Case 2: missing prerequisite -> exit code 2
    monkeypatch.setattr(
        mod,
        "build_local_steps",
        lambda *a: [
            mod.StepSpec(
                "missing-bin",
                ["nonexistent-tool-xyz"],
                REPO_ROOT,
                prereqs=[("bin", "nonexistent-tool-xyz")],
            )
        ],
    )
    rc2, payload2 = mod.run_local("docker-smoke", [], False, False, 30)
    assert rc2 == 2
    assert payload2["status"] == "prereq_error"
    assert payload2["steps"][0]["exit_code"] == 2
    assert "Missing executable" in payload2["steps"][0]["excerpt"]


def test_remote_missing_gh_returns_exit_2(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _load_verify_ci()
    monkeypatch.setattr(mod, "_gh_ready", lambda: (False, "gh CLI not found"))
    rc, payload = mod.run_remote("backend", 30)
    assert rc == 2
    assert payload["status"] == "prereq_error"
    assert any(s["name"] == "gh-auth" for s in payload["steps"])


def test_auto_never_falls_back_to_local(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _load_verify_ci()
    monkeypatch.setattr(mod, "_remote_worktree_ready", lambda: (False, "uncommitted"))
    monkeypatch.setattr(mod, "run_local", lambda *args: pytest.fail("unexpected local fallback"))
    assert mod.main(["--pipeline", "backend", "--mode", "auto"]) == 2


def test_remote_requires_clean_pushed_commit(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _load_verify_ci()
    monkeypatch.setattr(mod, "_git", lambda *args: (0, " M file.py"))
    assert mod._remote_worktree_ready()[0] is False
    monkeypatch.setattr(mod, "_git", lambda *args: (0, ""))
    monkeypatch.setattr(mod, "_head_matches_remote", lambda: False)
    assert mod._remote_worktree_ready()[0] is False
    monkeypatch.setattr(mod, "_head_matches_remote", lambda: True)
    assert mod._remote_worktree_ready()[0] is True


def test_remote_requires_selected_jobs_and_gate() -> None:
    mod = _load_verify_ci()
    jobs = [
        {"name": "Backend", "conclusion": "success"},
        {"name": "CI Gate", "conclusion": "success"},
    ]
    assert mod._required_jobs_passed("backend", jobs)
    assert not mod._required_jobs_passed("docs", jobs)
    jobs[0]["conclusion"] = "skipped"
    assert not mod._required_jobs_passed("backend", jobs)
    assert not mod._required_jobs_passed("backend", [])
