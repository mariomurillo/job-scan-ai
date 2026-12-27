---
name: subagent-two-turn-limit
description: Scope subagents launched via invoke_subagent or spawn_agent to at most two tool calls, with separate review and implementation guidance.
---

# Subagent Two-Call Limit

When delegating through `invoke_subagent` or `spawn_agent`, instruct each subagent to use at most **two tool calls**. Each tool invocation counts once, including an orchestration call grouping internal operations; the final response does not count. This is an instruction, not technical enforcement. If the runner uses a different metric, document the difference or report that the count cannot be verified. Higher-priority instructions and the user's requirements prevail.

## Coordinator preparation

- Read relevant context and verification expectations; partition work into small, non-overlapping tasks.
- Provide exact paths, constraints, relevant skill instructions, expected output and verification where appropriate. Permit necessary targeted exploration.
- Preserve required checks. If the budget is insufficient, split the work or have the subagent report the remaining work to the coordinator; never claim unrun checks passed.

## Prompt for review

```text
Inspect [paths and question]. Use at most two tool calls. Do not edit files. Report evidence, uncertainty and any unfinished work.
Context and relevant rules: [details]
```

## Prompt for implementation

```text
Implement [change] in [paths] under the constraints below. Use at most two tool calls. Run [verification] when appropriate; report changes, results and any unfinished work. If the budget prevents completion or verification, stop and report the blocker to the coordinator.
Context and relevant rules: [details]
```

The coordinator reviews results and performs or delegates any remaining integration and verification. Report failed commands and access restrictions accurately.
