---
name: create-project-spec
description: Create a project specification or its companion progress log under .agents, and maintain its context index.
---

# Create Project Spec

Save project specifications in `.agents/specs/<topic>-spec.md` and companion progress logs as `<topic>-progress.md` (never in `docs/`, unless explicitly requested by the user). Check existing contracts and decisions first so the proposal does not contradict them; identify it as `status: proposed` until implemented.

## Declarative CI verification contract

Every new spec must declare how CI/CD validates it so agents delegate checks to `ci-pipeline-verification`:

1. **YAML frontmatter:**
   ```yaml
   ---
   status: proposed            # proposed | active | archived | superseded
   created: YYYY-MM-DD
   scope: backend              # docs | backend | frontend | fullstack
   ci_pipelines: [backend]     # docs | fast | backend | frontend | docker-smoke | e2e | fullstack-docker
   ci_test_targets: []         # optional targeted test paths
   requires_docker_smoke: false
   ---
   ```
2. **Split acceptance vs verification:** list observable behavioral acceptance criteria separately from an automated verification table (`Criterion | Pipeline | Job / Target | automated | manual_only`). Avoid imperative test/Docker log loops in prose.
3. **Compact evidence:** record only `ref` (SHA / CI `run_id` / URL), `mode`, date, and step pass/fail summary — never paste raw logs.

## Lifecycle & permissions

Once implemented or superseded, use `archive-spec` to move files to `.agents/history/specs/` and update references. After changes, follow `project-context` to rebuild and check the context index. If `.agents/` is not writable, report the restriction and request access rather than silently choosing another permanent path.
