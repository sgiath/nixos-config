---
name: sol-loop
description: "Use when the user says 'sol loop': review the current change with gpt-6.2-sol in the Codex harness in budgeted rounds, fixing agreed findings until it approves or the budget ends."
---

# Sol loop

Review the current change with one reviewer, Sol in the Codex harness (T3 provider instance `codex`, model
`gpt-6.2-sol`, `reasoningEffort: high`), in rounds until it
approves or the round budget ends. Resolve the exact model through `orchestrator_capabilities`; if Sol is unavailable, report it and do not
substitute another model or harness.

Write the brief from verified-work's [review brief](../verified-work/references/independent-review.md) and follow
its review rounds: fixed scope, read-only reviewer, severities, ledger, budget and stop rules. Start each round as a
new `delegate_task` carrying the original brief and the ledger; do not message the backing child thread. Production
fixes follow verified-work's role routing.

The invocation authorizes fixing agreed findings within the task's scope; it does not extend the round budget. Do not push during the loop. After agreement,
push only when the user asked to push, ship or update the PR.
