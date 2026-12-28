---
name: docker-rebuild-after-changes
description: Rebuild and verify the Docker Compose stack after runtime-affecting changes; coordinate one rebuild for the completed task, owned by its coordinator or one delegate.
---

# Docker Rebuild After Changes

Ensure the running Docker Compose stack reflects the latest implemented changes. The task coordinator owns this workflow after all applicable changes are complete, or may delegate it to one agent. Do not trigger duplicate rebuilds for separate contributions to the same task.

## When to run

Run this workflow after finishing any backend (`backend/`) or frontend (`frontend/`) code, configuration, dependency, or Dockerfile/compose change. Skip only for pure read-only queries or docs-only edits that do not affect runtime.

## Procedure

1. **Check for port conflicts (if needed)**:
   - Check whether port 8000 is already bound by a native process (e.g., `lsof -i :8000`) and stop any native `uvicorn` process competing with Docker on port 8000, as directed by `context.md`. Do this only when the task permissions authorize stopping that process; otherwise report the conflict to the coordinator.

2. **Rebuild and recreate the stack** from the repository root, if permitted:
   ```bash
   docker compose up -d --build --force-recreate
   ```

3. **Verify services are healthy**:
   - Check container status:
     ```bash
     docker compose ps
     ```
   - Verify backend health (expects `{"status":"ok",...}`):
     ```bash
     curl -fsS http://127.0.0.1:8000/api/v1/health
     ```
   - Verify frontend responds (expects HTTP 200):
     ```bash
     curl -fsSI http://127.0.0.1:5173
     ```

4. **Troubleshoot failures**:
   - If a container fails to start or fails health verification, inspect logs:
     ```bash
     docker compose logs --tail=50 backend frontend
     ```
   - Report or fix the issue before finishing, within the task's permissions.

## Reporting

Report whether the Docker containers were rebuilt with `docker compose up -d --build --force-recreate` and whether health checks passed. If permissions, unavailable tooling, or a conflict prevented the operation, state that specific blocker instead of claiming completion.
