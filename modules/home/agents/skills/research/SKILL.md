---
name: research
disable-model-invocation: true
description: "Manual only: invoke /research or explicitly ask to research a question and save a source-cited repository note. Never auto-trigger for routine lookups or delegated triage subagents."
---

# Research a question and save a source-cited note

Run ONLY when the user invokes `/research` or explicitly asks to research a question and save a source-cited
repository note. Never select this skill automatically for routine lookups or delegated triage subagents. Preserve
`disable-model-invocation: true` in this skill's frontmatter when maintaining it.

For research that is a step in a larger implementation/investigation, use skill://verified-work's existing gates
and handoff record. Save the note requested here without turning a hypothesis into a verified diagnosis or starting
implementation/publication. If required evidence or reproduction cannot be obtained, ask how to proceed under its
blocker rule. Source-supported conclusions and clearly stated unknowns can satisfy a research-only request.

Split independent research angles between subagents when useful; keep a narrow lookup in one context.

Use fresh context, not forked context, unless the user explicitly asks otherwise. Delegated researchers should inspect sources directly instead of relying on the main conversation history.

Follow skill://verified-work's delegation guidance: gather short evidence directly in the current thread, and
delegate long-running or parallel independent research angles to fresh subagents. Preserve the research-only scope.
In T3, use native subagents where supported, or `delegate_task` when cross-provider delegation or explicit settings
are requested (resolving IDs via `orchestrator_capabilities`). Supply the question, source pointers and output
contract explicitly. Retain async task IDs and yield for completion notifications; do not create separate top-level
threads to obtain fresh context.

Give delegated agents task-specific briefs rather than requiring named agent types:
- External research: official docs, standards, ecosystem changes, benchmarks and primary-source evidence.
- Codebase research: local implementation patterns, repository constraints and affected files.

1. Investigate the question against **primary sources** - official docs, source code, specs, first-party APIs and academic papers - not a secondary write-up of them. Follow every claim back to the source that owns it.
2. *Practical tradeoffs* - compare options, risks, edge cases, maintenance cost, and what would be easiest to validate.

Adapt the angles when the question calls for it:
- Library/API questions: include official docs and recent examples.
- Architecture decisions: include local module boundaries, dependency direction, and migration cost.
- Debugging questions: include likely failure modes, local call paths, and exact error evidence.
- UI/product questions: include user flow, accessibility, design precedent, and implementation constraints.
- Time-sensitive topics: include a recent-developments angle and prefer current sources, checking their publication date and applicable version.

## Result

Write the findings to a single Markdown file, citing each claim's source. Save it where the repo already keeps such notes; match the existing convention, and if there is none, put it in `.agents/research/`
