---
name: project-context
description: Navigate the repository progressively through context.md, the SQLite FTS5 context index (.agents/context/context.db), and ADRs; coordinate a single context-index rebuild/check after changes when authorized.
---

# Project Context (Progressive Disclosure)

Use repository context in proportion to the task. For repository implementation, debugging, or design work, follow L0 -> L1 -> L2 before scanning files broadly. For a narrow task whose needed file or fact is already identified, read the relevant context and target directly without unnecessary broad exploration.

- **L0 (Orient):** Read `context.md`. Read `.agents/README.md` when routing between specs, decisions, runbooks, or plans is needed.
- **L1 (Locate):** When the index exists and is readable, query `.agents/context/context.db` with `search_idx MATCH` (filtering `is_test = 0` for production code) and check `.agents/decisions/INDEX.md` for binding design rules.
  ```bash
  sqlite3 .agents/context/context.db \
    "SELECT entity_type, ref, title FROM search_idx WHERE search_idx MATCH 'your query' LIMIT 15;"
  sqlite3 .agents/context/context.db \
    "SELECT path, summary FROM files WHERE is_test = 0 AND status = 'active' AND area = 'backend';"
  ```
- **L2 (Deep Read):** Open only the targeted file in `.agents/docs/specs/`, `.agents/specs/`, `.agents/decisions/`, `.agents/runbooks/`, or source code. `.agents/history/` is indexed with `area = 'history'` and `status = 'archived'` (filtered out by default `status = 'active'` queries); open `.agents/history/INDEX.md` only for forensic/historical context.

## After Changes

After implemented code, docs, or architecture changes, the coordinator for the task is responsible for one final context-index rebuild/check, or may delegate that single operation to one agent. Do not have each contributor rebuild it independently. If an implemented spec is being archived, complete the archive-spec workflow before that final rebuild.

Run the check only when the task's permissions allow the operation and the required files/tooling are available:

```bash
backend/.venv/bin/python scripts/build_context_index.py --check
```

Update `context.md` or `.agents/context/topics.json` only if major modules, invariants, or topic boundaries changed. Respect filesystem and tool permissions; do not modify protected files or bypass a denied operation. Report a blocked check to the coordinator with the specific restriction.
