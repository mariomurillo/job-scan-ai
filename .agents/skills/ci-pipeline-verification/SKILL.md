---
name: ci-pipeline-verification
description: Verify code, spec, or Docker changes via scripts/verify_ci.py (local or GitHub Actions) with GitHub Actions first and compact output instead of ad-hoc test/Docker loops.
---

# CI Pipeline Verification

Delegate lint, typecheck, test, coverage, Docker smoke, and E2E verification to `scripts/verify_ci.py` and `.github/workflows/ci.yml` to avoid burning tokens on raw logs.

## When to run

- **Use:** after implementing code, config, or spec changes, and before `archive-spec` Step 1.
- **Skip:** pure read-only queries or initial spec drafting (docs-only edits need only `docs`).
- **Single owner:** the task coordinator (or one delegate) runs the final gate; do not duplicate across contributors.

## Pipeline selection & invocation (1 tool call)

Prefer the spec's YAML frontmatter (`--from-spec`); otherwise let `--detect` infer from `git status` (`docs`, `backend`, `frontend`, `fullstack-docker`) or pass `--pipeline <name>` (`fast` for lint/typecheck only):

```bash
python3 scripts/verify_ci.py --from-spec .agents/specs/<topic>-spec.md --mode auto --format text
python3 scripts/verify_ci.py --pipeline <docs|fast|backend|frontend|docker-smoke|e2e|fullstack-docker> --mode <auto|remote|local> --format text
```

- **`auto` (default):** requires `remote` GitHub Actions. If remote prerequisites fail, report the blocker; never silently fall back to local.
- **`remote`:** requires a clean working tree and a pushed HEAD, then attaches to or triggers `ci.yml` and returns a compact summary. Verify the run SHA and required jobs; skipped or missing required jobs are not evidence of a pass.
- **`local`:** use only if the user explicitly requests or authorizes local verification for the task. It writes raw logs to `.ci-logs/<run-id>/<step>.log` (gitignored); it does not substitute for required remote checks.

## Anti-bloat & reporting

1. Do not run full suites or `docker compose up --build` / `docker compose logs` manually when a pipeline covers them.
2. Read failures lazily from the compact digest; open `.ci-logs/` with narrow line ranges only if needed.
3. Fix all errors from `--keep-going` before re-running. Fits `subagent-two-turn-limit` in 1 tool call.
4. Exit codes: `0` pass (record `ref`, `mode`, date, step summary — never raw logs), `1` verification failure, `2` prerequisite/environment blocker (report the blocker; never replace required GitHub checks with local results).
