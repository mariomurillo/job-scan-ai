#!/usr/bin/env python3
"""Unified deterministic CI/CD verification runner with compact agent-friendly output.

Exit codes:
  0 - All selected verification steps passed.
  1 - One or more verification steps failed (code/test/lint/coverage/smoke/context defect).
  2 - Missing prerequisite or environment blocker (venv, node_modules, docker, gh auth).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
FRONTEND_DIR = REPO_ROOT / "frontend"
E2E_DIR = REPO_ROOT / "e2e"
LOG_ROOT = REPO_ROOT / ".ci-logs"

VALID_PIPELINES = (
    "docs",
    "fast",
    "backend",
    "frontend",
    "docker-smoke",
    "e2e",
    "fullstack-docker",
)

REMOTE_PIPELINE_MAP = {
    "docs": "docs",
    "fast": "all",
    "backend": "backend",
    "frontend": "frontend",
    "docker-smoke": "docker-smoke",
    "e2e": "e2e",
    "fullstack-docker": "all",
}

MAX_EXCERPT_LINES = 12
MAX_TOTAL_EXCERPT_CHARS = 1500
DEFAULT_STEP_TIMEOUT_S = 600


@dataclass
class StepSpec:
    name: str
    cmd: list[str]
    cwd: Path
    prereqs: list[tuple[str, str]] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    timeout_s: int = DEFAULT_STEP_TIMEOUT_S


@dataclass
class StepResult:
    name: str
    status: str  # pass | fail | prereq_error | skipped
    duration_s: float
    exit_code: int
    log_path: str | None = None
    excerpt: str | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "name": self.name,
            "status": self.status,
            "duration_s": round(self.duration_s, 2),
            "exit_code": self.exit_code,
        }
        if self.log_path:
            out["log_path"] = self.log_path
        if self.excerpt:
            out["excerpt"] = self.excerpt
        return out


def _backend_bin(name: str) -> str:
    venv_bin = BACKEND_DIR / ".venv" / "bin" / name
    if venv_bin.exists():
        return str(venv_bin)
    found = shutil.which(name)
    return found or str(venv_bin)


def _python_for_repo() -> str:
    venv_py = BACKEND_DIR / ".venv" / "bin" / "python"
    return str(venv_py) if venv_py.exists() else sys.executable


def _git(*args: str) -> tuple[int, str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, proc.stdout.strip()


def detect_pipeline_from_git() -> str:
    rc, out = _git("status", "--porcelain")
    if rc != 0 or not out:
        return "docs"
    paths = [line[3:].strip().split(" -> ")[-1] for line in out.splitlines() if len(line) > 3]
    has_backend = any(
        p.startswith("backend/")
        or p in ("scripts/check_backend_coverage.py", "scripts/check_implications.py")
        for p in paths
    )
    has_frontend = any(p.startswith("frontend/") for p in paths)
    has_docker_or_e2e = any(
        p.startswith("e2e/")
        or p.startswith("docker-compose")
        or p.endswith("Dockerfile")
        or p in ("scripts/smoke.sh", "scripts/verify-stack.sh")
        for p in paths
    )
    if has_docker_or_e2e or (has_backend and has_frontend):
        return "fullstack-docker"
    if has_backend:
        return "backend"
    if has_frontend:
        return "frontend"
    return "docs"


def parse_spec_frontmatter(spec_path: Path) -> tuple[str, list[str]]:
    text = spec_path.read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.DOTALL)
    if not m:
        return detect_pipeline_from_git(), []
    fm = m.group(1)
    requires_docker = bool(re.search(r"^requires_docker_smoke:\s*true\b", fm, re.MULTILINE))
    pipelines = _yaml_list_values(fm, "ci_pipelines")
    targets = _yaml_list_values(fm, "ci_test_targets")
    if requires_docker or "fullstack-docker" in pipelines or (
        "backend" in pipelines and "frontend" in pipelines
    ):
        return "fullstack-docker", targets
    for candidate in ("backend", "frontend", "docker-smoke", "e2e", "fast", "docs"):
        if candidate in pipelines:
            return candidate, targets
    return detect_pipeline_from_git(), targets


def _yaml_list_values(frontmatter: str, key: str) -> list[str]:
    inline = re.search(rf"^{re.escape(key)}:\s*\[([^\]]*)\]", frontmatter, re.MULTILINE)
    if inline:
        return [item.strip().strip("'\"") for item in inline.group(1).split(",") if item.strip()]
    block = re.search(rf"^{re.escape(key)}:\s*\n((?:\s+-\s+.*\n?)*)", frontmatter, re.MULTILINE)
    if not block:
        return []
    return [m.strip().strip("'\"") for m in re.findall(r"^\s*-\s*(\S+)\s*$", block.group(1), re.M)]


def _check_prereq(kind: str, target: str) -> str | None:
    if kind == "bin":
        if Path(target).exists() or shutil.which(target):
            return None
        return f"Missing executable: {target}"
    if kind == "path":
        if Path(target).exists():
            return None
        return f"Missing required path: {target}"
    return None


def _extract_failure_excerpt(raw: str) -> str:
    lines = [ln.rstrip() for ln in raw.splitlines() if ln.strip()]
    if not lines:
        return "(no output)"
    interesting = [
        ln
        for ln in lines
        if re.search(
            r"(FAIL|FAILED|ERROR|error:|AssertionError|Would reformat|E\d{3}|F\d{3}|×|✘|missing|Missing)",
            ln,
        )
    ]
    chosen = interesting[-MAX_EXCERPT_LINES:] if interesting else lines[-MAX_EXCERPT_LINES:]
    return "\n".join(chosen)[:MAX_TOTAL_EXCERPT_CHARS]


def build_local_steps(
    pipeline: str,
    log_dir: Path,
    targets: list[str],
    warn_context: bool,
    timeout_s: int,
) -> list[StepSpec]:
    py = _python_for_repo()
    ruff = _backend_bin("ruff")
    mypy = _backend_bin("mypy")
    pytest_bin = _backend_bin("pytest")
    cov_json = log_dir / "coverage.json"

    backend_prereqs = [("path", str(BACKEND_DIR / ".venv"))]
    frontend_prereqs = [("path", str(FRONTEND_DIR / "node_modules")), ("bin", "npm")]
    e2e_prereqs = [("path", str(E2E_DIR / "node_modules")), ("bin", "npx")]

    docs_steps = [
        StepSpec(
            name="context-index",
            cmd=[
                py,
                "scripts/build_context_index.py",
                "--check",
                *(["--warn-only"] if warn_context else []),
            ],
            cwd=REPO_ROOT,
            timeout_s=min(timeout_s, 120),
        )
    ]
    if (BACKEND_DIR / ".venv").exists():
        docs_steps.insert(
            0,
            StepSpec(
                name="check-implications",
                cmd=[py, "scripts/check_implications.py"],
                cwd=REPO_ROOT,
                prereqs=backend_prereqs,
                timeout_s=min(timeout_s, 60),
            ),
        )

    backend_static = [
        StepSpec("backend-ruff-check", [ruff, "check", "."], BACKEND_DIR, backend_prereqs, timeout_s=min(timeout_s, 120)),
        StepSpec("backend-ruff-format", [ruff, "format", "--check", "."], BACKEND_DIR, backend_prereqs, timeout_s=min(timeout_s, 120)),
        StepSpec("backend-mypy", [mypy, "app"], BACKEND_DIR, backend_prereqs, timeout_s=min(timeout_s, 180)),
    ]

    frontend_static = [
        StepSpec("frontend-lint", ["npm", "run", "lint"], FRONTEND_DIR, frontend_prereqs, timeout_s=min(timeout_s, 120)),
        StepSpec("frontend-typecheck", ["npm", "run", "typecheck"], FRONTEND_DIR, frontend_prereqs, timeout_s=min(timeout_s, 120)),
    ]

    backend_targets = [
        t[len("backend/") :] if t.startswith("backend/") else t
        for t in targets
        if t.startswith("backend/") or t.startswith("tests/")
    ]
    if backend_targets:
        backend_test_steps = [
            StepSpec(
                "backend-pytest",
                [pytest_bin, "-q", *backend_targets],
                BACKEND_DIR,
                backend_prereqs,
                timeout_s=timeout_s,
            )
        ]
    else:
        backend_test_steps = [
            StepSpec(
                "backend-pytest",
                [pytest_bin, "-q", "--cov=app", f"--cov-report=json:{cov_json}"],
                BACKEND_DIR,
                backend_prereqs,
                timeout_s=timeout_s,
            ),
            StepSpec(
                "backend-coverage",
                [py, "scripts/check_backend_coverage.py", str(cov_json)],
                REPO_ROOT,
                backend_prereqs,
                timeout_s=min(timeout_s, 60),
            ),
            StepSpec(
                "check-implications",
                [py, "scripts/check_implications.py"],
                REPO_ROOT,
                backend_prereqs,
                timeout_s=min(timeout_s, 60),
            ),
        ]

    frontend_targets = [
        t[len("frontend/") :] if t.startswith("frontend/") else t
        for t in targets
        if t.startswith("frontend/") or t.startswith("src/")
    ]
    if frontend_targets:
        frontend_test_steps = [
            StepSpec(
                "frontend-test",
                ["npx", "vitest", "run", *frontend_targets],
                FRONTEND_DIR,
                frontend_prereqs,
                timeout_s=timeout_s,
            )
        ]
    else:
        frontend_test_steps = [
            StepSpec("frontend-test", ["npm", "run", "test:coverage"], FRONTEND_DIR, frontend_prereqs, timeout_s=timeout_s),
            StepSpec("frontend-build", ["npm", "run", "build"], FRONTEND_DIR, frontend_prereqs, timeout_s=min(timeout_s, 180)),
        ]

    docker_steps = [
        StepSpec(
            "docker-smoke",
            ["bash", "scripts/verify-stack.sh", "--isolated"],
            REPO_ROOT,
            prereqs=[("bin", "docker"), ("path", str(REPO_ROOT / "scripts" / "verify-stack.sh"))],
            timeout_s=timeout_s,
        )
    ]

    e2e_steps = [
        StepSpec(
            "e2e",
            ["npx", "playwright", "test"],
            E2E_DIR,
            prereqs=[*e2e_prereqs, *backend_prereqs, *frontend_prereqs],
            timeout_s=timeout_s,
        )
    ]

    if pipeline == "docs":
        return docs_steps
    if pipeline == "fast":
        return [*backend_static, *frontend_static]
    if pipeline == "backend":
        return [*backend_static, *backend_test_steps]
    if pipeline == "frontend":
        return [*frontend_static, *frontend_test_steps]
    if pipeline == "docker-smoke":
        return docker_steps
    if pipeline == "e2e":
        return e2e_steps
    return [*backend_static, *backend_test_steps, *frontend_static, *frontend_test_steps, *docker_steps, *e2e_steps, *docs_steps]


def run_local(
    pipeline: str,
    targets: list[str],
    fail_fast: bool,
    warn_context: bool,
    timeout_s: int,
) -> tuple[int, dict[str, Any]]:
    run_id = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    log_dir = LOG_ROOT / run_id
    log_dir.mkdir(parents=True, exist_ok=True)
    _, sha = _git("rev-parse", "--short", "HEAD")

    steps = build_local_steps(pipeline, log_dir, targets, warn_context, timeout_s)
    results: list[StepResult] = []
    t_start = time.monotonic()
    overall_rc = 0

    for spec in steps:
        prereq_err = next(
            (msg for kind, target in spec.prereqs if (msg := _check_prereq(kind, target))),
            None,
        )
        if prereq_err:
            results.append(
                StepResult(
                    name=spec.name,
                    status="prereq_error",
                    duration_s=0.0,
                    exit_code=2,
                    excerpt=prereq_err,
                )
            )
            overall_rc = 2 if overall_rc == 0 else overall_rc
            if fail_fast:
                break
            continue

        step_t0 = time.monotonic()
        env = os.environ.copy()
        env.update(spec.env)
        log_file = log_dir / f"{spec.name}.log"
        try:
            rel_log = str(log_file.relative_to(REPO_ROOT))
        except ValueError:
            rel_log = str(log_file)
        try:
            proc = subprocess.run(
                spec.cmd,
                cwd=spec.cwd,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=spec.timeout_s,
                check=False,
            )
            log_file.write_text(proc.stdout or "", encoding="utf-8")
            dur = time.monotonic() - step_t0
            if proc.returncode == 0:
                results.append(StepResult(spec.name, "pass", dur, 0))
            else:
                excerpt = _extract_failure_excerpt(proc.stdout or "")
                code = 2 if proc.returncode == 2 else 1
                status = "prereq_error" if code == 2 else "fail"
                results.append(StepResult(spec.name, status, dur, proc.returncode, rel_log, excerpt))
                overall_rc = 1 if (overall_rc == 0 or code == 1) else code
                if fail_fast:
                    break
        except subprocess.TimeoutExpired as exc:
            out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            log_file.write_text(out + f"\nTIMEOUT after {spec.timeout_s}s\n", encoding="utf-8")
            dur = time.monotonic() - step_t0
            results.append(
                StepResult(
                    spec.name,
                    "fail",
                    dur,
                    124,
                    rel_log,
                    f"Timed out after {spec.timeout_s}s",
                )
            )
            overall_rc = 1
            if fail_fast:
                break

    payload = {
        "pipeline": pipeline,
        "mode": "local",
        "status": "pass" if overall_rc == 0 else ("prereq_error" if overall_rc == 2 else "fail"),
        "ref": sha or "unknown",
        "duration_s": round(time.monotonic() - t_start, 2),
        "steps": [r.to_dict() for r in results],
    }
    return overall_rc, payload


def _gh_ready() -> tuple[bool, str]:
    if not shutil.which("gh"):
        return False, "gh CLI not found in PATH"
    proc = subprocess.run(["gh", "auth", "status"], cwd=REPO_ROOT, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout).strip().splitlines()
        return False, msg[0] if msg else "gh auth status failed"
    return True, "ok"


def _head_matches_remote() -> bool:
    rc_h, head = _git("rev-parse", "HEAD")
    rc_u, upstream = _git("rev-parse", "@{u}")
    return rc_h == 0 and rc_u == 0 and head == upstream


def _remote_worktree_ready() -> tuple[bool, str]:
    rc, status = _git("status", "--porcelain")
    if rc != 0:
        return False, "Unable to inspect the working tree."
    if status:
        return False, "Uncommitted changes cannot be verified by GitHub Actions; commit and push them first."
    if not _head_matches_remote():
        return False, "HEAD must match its pushed upstream before remote verification."
    return True, "ok"


def _required_jobs_passed(pipeline: str, jobs: list[dict[str, Any]]) -> bool:
    required = {
        "docs": {"Docs & Context Index"},
        "backend": {"Backend"},
        "frontend": {"Frontend"},
        "docker-smoke": {"Docker Smoke"},
        "e2e": {"E2E (1/2)", "E2E (2/2)"},
        "fast": {"Docs & Context Index", "Backend", "Frontend", "Docker Smoke", "E2E (1/2)", "E2E (2/2)"},
        "fullstack-docker": {"Docs & Context Index", "Backend", "Frontend", "Docker Smoke", "E2E (1/2)", "E2E (2/2)"},
    }
    successful = {job.get("name") for job in jobs if job.get("conclusion") == "success"}
    return required.get(pipeline, set()) <= successful and "CI Gate" in successful


def run_remote(pipeline: str, timeout_s: int) -> tuple[int, dict[str, Any]]:
    ok, reason = _gh_ready()
    if not ok:
        return 2, {
            "pipeline": pipeline,
            "mode": "remote",
            "status": "prereq_error",
            "ref": "unknown",
            "duration_s": 0.0,
            "steps": [{"name": "gh-auth", "status": "prereq_error", "duration_s": 0.0, "exit_code": 2, "excerpt": reason}],
        }

    t0 = time.monotonic()
    _, sha = _git("rev-parse", "HEAD")
    _, branch = _git("rev-parse", "--abbrev-ref", "HEAD")
    mapped = REMOTE_PIPELINE_MAP[pipeline]

    # Attach to existing run for current commit, or trigger workflow_dispatch.
    find = subprocess.run(
        ["gh", "run", "list", "--commit", sha, "--workflow", "ci.yml", "--limit", "1", "--json", "databaseId,status,url"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    runs = json.loads(find.stdout) if find.returncode == 0 and find.stdout.strip() else []
    run_id: int | None = runs[0]["databaseId"] if runs else None

    if run_id is None:
        trig = subprocess.run(
            ["gh", "workflow", "run", "ci.yml", "--ref", branch, "-f", f"pipeline={mapped}"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if trig.returncode != 0:
            return 2, {
                "pipeline": pipeline,
                "mode": "remote",
                "status": "prereq_error",
                "ref": sha[:7],
                "duration_s": round(time.monotonic() - t0, 2),
                "steps": [
                    {
                        "name": "gh-workflow-run",
                        "status": "prereq_error",
                        "duration_s": round(time.monotonic() - t0, 2),
                        "exit_code": trig.returncode,
                        "excerpt": (trig.stderr or trig.stdout).strip()[:400],
                    }
                ],
            }
        for _ in range(12):
            time.sleep(2)
            poll = subprocess.run(
                ["gh", "run", "list", "--branch", branch, "--workflow", "ci.yml", "--limit", "1", "--json", "databaseId,headSha"],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            found = json.loads(poll.stdout) if poll.returncode == 0 and poll.stdout.strip() else []
            if found and found[0].get("headSha", "").startswith(sha[:7]):
                run_id = found[0]["databaseId"]
                break

    if run_id is None:
        return 2, {
            "pipeline": pipeline,
            "mode": "remote",
            "status": "prereq_error",
            "ref": sha[:7],
            "duration_s": round(time.monotonic() - t0, 2),
            "steps": [{"name": "gh-run-lookup", "status": "prereq_error", "duration_s": round(time.monotonic() - t0, 2), "exit_code": 2, "excerpt": "Could not locate triggered workflow run"}],
        }

    watch = subprocess.run(
        ["gh", "run", "watch", str(run_id), "--interval", "15", "--exit-status"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )
    view = subprocess.run(
        ["gh", "run", "view", str(run_id), "--json", "conclusion,url,jobs"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    meta = json.loads(view.stdout) if view.returncode == 0 and view.stdout.strip() else {}
    jobs = meta.get("jobs", [])
    steps = [
        {
            "name": j.get("name", "job"),
            "status": "pass" if j.get("conclusion") == "success" else ("skipped" if j.get("conclusion") == "skipped" else "fail"),
            "exit_code": 0 if j.get("conclusion") in ("success", "skipped") else 1,
        }
        for j in jobs
    ]
    passed = (
        watch.returncode == 0
        and meta.get("conclusion") == "success"
        and _required_jobs_passed(pipeline, jobs)
    )
    payload: dict[str, Any] = {
        "pipeline": pipeline,
        "mode": "remote",
        "status": "pass" if passed else "fail",
        "ref": f"{sha[:7]} (run {run_id})",
        "url": meta.get("url", ""),
        "duration_s": round(time.monotonic() - t0, 2),
        "steps": steps,
    }
    if meta.get("conclusion") == "success" and not _required_jobs_passed(pipeline, jobs):
        payload["failure_excerpt"] = "Required jobs did not run successfully for this pipeline."
    elif not passed:
        fail_log = subprocess.run(
            ["gh", "run", "view", str(run_id), "--log-failed"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        payload["failure_excerpt"] = _extract_failure_excerpt(fail_log.stdout or fail_log.stderr or "")
    return (0 if passed else 1), payload


def format_text(payload: dict[str, Any]) -> str:
    lines = [
        f"CI [{payload['pipeline']}] mode={payload['mode']} status={payload['status'].upper()} ref={payload['ref']} duration={payload['duration_s']}s"
    ]
    if payload.get("url"):
        lines.append(f"url: {payload['url']}")
    for s in payload.get("steps", []):
        dur = f" ({s['duration_s']}s)" if "duration_s" in s else ""
        log = f" log={s['log_path']}" if s.get("log_path") else ""
        lines.append(f"  [{s['status'].upper():12s}] {s['name']}{dur} rc={s['exit_code']}{log}")
        if s.get("excerpt"):
            for el in str(s["excerpt"]).splitlines()[:MAX_EXCERPT_LINES]:
                lines.append(f"    | {el}")
    if payload.get("failure_excerpt"):
        lines.append("failure_excerpt:")
        for el in str(payload["failure_excerpt"]).splitlines()[:MAX_EXCERPT_LINES]:
            lines.append(f"  | {el}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic CI/CD verification runner")
    parser.add_argument("--pipeline", choices=VALID_PIPELINES, help="Verification pipeline to run")
    parser.add_argument("--from-spec", type=Path, help="Read pipeline and targets from spec frontmatter")
    parser.add_argument("--detect", action="store_true", help="Infer pipeline from git status")
    parser.add_argument("--mode", choices=("auto", "remote", "local"), default="auto")
    parser.add_argument("--targets", default="", help="Comma-separated test paths for targeted runs")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--keep-going", action="store_true", default=True, help="Run all steps (default)")
    group.add_argument("--fail-fast", action="store_true", help="Stop on first failed step")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--timeout", type=int, default=DEFAULT_STEP_TIMEOUT_S, help="Per-step timeout in seconds")
    parser.add_argument("--warn-context", action="store_true", help="Run context check with --warn-only")
    args = parser.parse_args(argv)

    targets = [t.strip() for t in args.targets.split(",") if t.strip()]
    pipeline = args.pipeline
    if not pipeline and args.from_spec:
        pipeline, spec_targets = parse_spec_frontmatter(args.from_spec)
        if not targets:
            targets = spec_targets
    if not pipeline:
        pipeline = detect_pipeline_from_git()

    mode = "remote" if args.mode == "auto" else args.mode
    if mode == "remote":
        ready, reason = _remote_worktree_ready()
        if ready:
            rc, payload = run_remote(pipeline, args.timeout)
        else:
            rc, payload = 2, {
                "pipeline": pipeline,
                "mode": "remote",
                "status": "prereq_error",
                "ref": "unverified",
                "duration_s": 0.0,
                "steps": [{"name": "remote-worktree", "status": "prereq_error",
                           "duration_s": 0.0, "exit_code": 2, "excerpt": reason}],
            }
    else:
        rc, payload = run_local(pipeline, targets, args.fail_fast, args.warn_context, args.timeout)

    if args.format == "json":
        print(json.dumps(payload, indent=2))
    else:
        print(format_text(payload))
    return rc


if __name__ == "__main__":
    sys.exit(main())
