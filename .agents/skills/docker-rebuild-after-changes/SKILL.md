---
name: docker-rebuild-after-changes
description: Refresh the live local Docker Compose stack after runtime-affecting changes via scripts/verify-stack.sh --rebuild; delegate spec/CI Docker verification to ci-pipeline-verification.
---

# Docker Rebuild After Changes

Ensure the user's **live local** Docker Compose stack (`:8000` / `:5173`) reflects the latest implemented changes. For spec verification, smoke tests, or CI validation, use `ci-pipeline-verification` (`--pipeline docker-smoke` or `fullstack-docker`) instead of rebuilding manually.

The task coordinator owns this workflow after all applicable changes are complete, or may delegate it to one agent. Do not trigger duplicate rebuilds for separate contributions to the same task.

## When to run

Run this workflow only when the user needs the running local Docker Compose stack refreshed after backend (`backend/`), frontend (`frontend/`), configuration, dependency, or Dockerfile/compose changes. Skip for pure read-only queries, docs-only edits, or when verification is handled solely by CI (`ci-pipeline-verification --mode remote`).

## Procedure (1 command)

Delegate all port checks, lockfile deduplication, BuildKit rebuild, health checks (`:8000/api/v1/health` and `:5173`), and compact log capture to `scripts/verify-stack.sh`:

```bash
bash scripts/verify-stack.sh --rebuild
```

- If exit code `2` reports a native `uvicorn` process holding port 8000 and task permissions authorize stopping it, re-run with `--kill-uvicorn`.
- Full build/container logs are saved to `.ci-logs/stack-rebuild-<run>.log` (gitignored). Do not run raw `docker compose up --build` or `docker compose logs` manually unless the compact failure digest lacks the root cause.

## Reporting

Report the compact status line from `scripts/verify-stack.sh --rebuild` (pass/fail, duration, health status). If permissions, unavailable Docker tooling (exit code `2`), or a port conflict prevented the rebuild, state that specific blocker instead of claiming completion.
