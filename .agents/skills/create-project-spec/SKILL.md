---
name: create-project-spec
description: Create a project specification or its companion progress log under .agents, and maintain its context index.
---

# Create Project Spec

When creating a project specification, save it in `.agents/specs/`, using a descriptive filename such as `<topic>-spec.md`. Keep any companion progress log there as `<topic>-progress.md`. Do not place project specs in the repository's `docs/` directory. Respect an explicit user instruction choosing another location.

Check existing specifications and decisions before writing so the new spec does not contradict binding contracts. Identify it as a proposal until implemented; do not overwrite the existing numbered contracts without an explicit reason.

Once a specification is implemented or superseded, use `archive-spec` to move it and any companion progress log into `.agents/history/specs/` and update references. After changes, follow `project-context` to rebuild and check the context index.

If `.agents/` is not writable, report the restriction and request the required access; do not silently substitute another permanent location. A temporary draft outside `.agents/` is acceptable while obtaining access, but is not the final spec.
