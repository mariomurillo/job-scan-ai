---
name: archive-spec
description: Archive an implemented or superseded specification (and its progress log) to .agents/history/specs/, updating frontmatter, INDEX.md, references, and the context index as part of the coordinator's single finalization workflow.
---

# Archive Spec

Use this workflow when a specification is completed or superseded and should leave active context. Keep it searchable under `area = 'history'` (`status = 'archived'`). The task coordinator owns archival and final index maintenance, or may delegate the archival workflow to one agent. Do not perform duplicate archival or index rebuilds when another contributor owns that work.

## Steps

If a user closes a spec with outstanding work or verification, first create a follow-up spec in `.agents/specs/` listing the remaining items and checks, and link both specs. Record actual status; closure does not imply those checks passed. Do not create an empty follow-up.

1. **Verify completion.** Confirm implementation, checks, and deploy are complete (a passing `ci-pipeline-verification` ref — `run_id`/SHA/date — suffices), or transfer remaining items to a follow-up. Distill living contracts into `.agents/docs/specs/01..03-*.md` or `.agents/decisions/` first.
2. **Move files.** Move the spec and any companion `*-progress.md` into `.agents/history/specs/` (or `.agents/history/research/` for historical research).
3. **Update frontmatter.** Add or update YAML frontmatter on each moved file:
   ```yaml
   status: archived
   archived_at: YYYY-MM-DD
   # replaced_by: .agents/docs/specs/01-...md  # optional
   ```
   Use `status: superseded` if replaced without implementing.
4. **Update index.** Add one row to `.agents/history/INDEX.md` with a relative link, type (`spec` / `progress` / `research`), date, and 1-line summary.
5. **Update references.** Fix or remove any references/links in `.agents/context/topics.json`, `context.md`, `.agents/README.md`, or related docs.
6. **Rebuild and verify.** As part of the coordinator's one final index maintenance operation (or the single delegated archival operation), run:
   ```bash
   backend/.venv/bin/python scripts/build_context_index.py --check
   ```
   Confirm 0 broken links, budget issues, orphan history files, or missing `topics.json` paths. Respect filesystem and tool permissions. If a required move, edit, or check is denied or unavailable, stop that operation and report the exact blocker; do not bypass permissions.
