---
name: verified-work
description: "Use for substantial implementation or investigation, and for any bug fix or behavior change however small, including one-line and existing-UI fixes, to split work into verifiable steps, validate the checks, and coordinate completion. A metadata or instruction edit or a narrow lookup does not need this workflow."
---

# Work through verifiable steps

Own the requested outcome, including evidence gathering, handoffs and verification. Choose the steps from the
uncertainties and observable contracts of the task; there is no universal sequence or required number of agents.
Select this skill automatically when substantial implementation or investigation, or any bug fix or behavior change, is
requested; no explicit invocation is needed.
Use a single check for a small task. For larger work, separate claims that can be checked independently, then
check their integration. Do not split by files or frontend/backend layers when neither piece proves useful behavior.

## Establish the gates

Before changing behavior, identify the requested outcome, acceptance criteria and authorized stop boundary.
Read the supplied evidence and relevant implementation. Distinguish observations, hypotheses and product decisions.
Resolve decisions already settled by the request or repository; ask about unresolved decisions that affect correctness.

Name the assumptions the change relies on: input scope, identifier uniqueness, value meanings and existing state.
Before building on a consequential data assumption, check the producer contract, enforced schema or representative
real input with bounded read-only queries; a convenient seed is not evidence of the input's actual shape. Record
the source and any remaining uncertainty. Do not retrieve personal data when counts or distributions suffice.
For importers, backfills and other data-writing tools, include both intended writes and triggered effects
(callbacks, jobs, notifications, webhooks, syncs) in the gates; prove them locally as described in
[runtime checks](references/runtime-checks.md#data-writing-tools).

For each necessary step, identify:

- The observable claim and its independent source of expected results: requirements, captured evidence,
  a worked example, an existing contract or a known-good baseline.
- The smallest artifact that makes the claim checkable: fixture, replay, synthetic page, test, query or benchmark.
- The executable check, required environment, expected result and dependencies on earlier gates.
- What the check cannot establish, including injected conditions and substituted dependencies.

Keep this in the task's existing plan or a short local working record when handoffs/resumption need it.
For substantial single changes that need durable state, use the `work-state` skill's task record in the CrazyEgg home
repository and a short working record outside tracked files elsewhere;
reuse Drive's existing state instead of creating a parallel record. Do not create a tracked plan, Agent Note or
new framework for every task. Update the record when evidence changes the necessary steps; preserve the requested
outcome and explain any changed gate.

Validate the check before relying on it. A bug reproduction must reach the relevant production path and match
the reported symptom, with a normal control where useful. Inject a plausible condition at a dependency boundary,
not the wrong result into the code being tested. Record the actual red run. A refactor uses behavior comparisons;
a performance task uses a comparable measured baseline. Do not manufacture a failing test for an instruction edit.
An exit code without an assertion about the claimed behavior is not verification.

A synthetic reproduction can establish a matching failure mechanism without establishing the customer's natural
trigger. Preserve that distinction through implementation and delivery. A successful synthetic check does not
automatically satisfy a gate requiring the original device, live dependency or production environment.

## When a gate cannot be established or met

A red test is expected work: investigate and fix it within the authorized scope. Pending builds, delegated tasks
and CI are bounded waits, not requests for user decisions. Correct actionable setup/tool errors and try reasonable
alternative seams or controlled fixtures before declaring a blocker.

If no faithful reproduction/check can be established, or a required gate cannot be met with a practical route
within the authorized scope and access, **ask the user how to proceed**. Include the gate, attempts and observed
failure, missing prerequisite, what remains unknown, and concrete options with a recommendation. Options may be
providing access/evidence, approving a narrower synthetic or hypothesis-only deliverable, changing scope, or stopping.

Stop work that depends on that gate until the user answers. Continue only independent authorized work that does
not assume it passed. Do not silently weaken assertions, replace the gate with a nearby passing check, call a
documented limitation a waiver, or publish the result as complete. A delegate reports the blocker to its owner;
the owner asks once and records the answer. Time passing is not an answer. Preserve artifacts for resumption.

An unattended scheduled run has nobody to ask. Its task prompt is the user's answer in advance: use the authority
it grants, record anything beyond it as a blocker with the gate, evidence and options, and continue with
independent work instead of waiting.

When the user changes or explicitly accepts a limited gate, record the decision and the remaining limitation.
If the same unresolved blocker persists, keep the question pending rather than restarting experiments or asking
again. New evidence or an answer can reopen the loop.

## Route work by role

Unless the user chooses differently for this task, use these roles. Always run each subscription's models in its
native harness, never through a third-party harness (OpenCode, Pi, fx) or another provider's harness:

- OpenAI models in **Codex** (T3 `codex`, option `reasoningEffort`)
- Anthropic models in **Claude Code** (T3 `claudeAgent`, option `effort`)
- Gemini models in **Antigravity** (T3 `antigravity`, option `thought_level`)
- Grok models in **Grok** (T3 `grok`, option `reasoningEffort`)

The current thread does the short work in front of it, whatever its model: reading code, lookups, answering
questions, short investigations, a red test it can write and run in a few minutes, and quick checks. Delegating that
work costs more than it saves: Sol is slower per step than Gemini 4 Neon or Opus, and the delegate re-reads what
the owner already read to write the brief. Delegate a phase when its own role needs another model (production code
on a Sol thread), or when it fits a specialist row below. A small fix on a Gemini 4 Neon or Opus thread can stay
in that thread from diagnosis to its own red/green run. Never delegate between Gemini 4 Neon and Opus 5.5 just to
swap implementation models.

| Work | Role: native harness and model |
| --- | --- |
| Default general work and production code: deciding where and how to fix production code, production design and seam placement, refactoring, existing UI updates without a new design, and the committed regression test | Gemini 4 Neon: Antigravity (`antigravity`, `gemini-4-neon`). Opus 5.5 in Claude Code (`claudeAgent`, `claude-opus-5-5`) is the peer implementation model when the thread already runs on Opus or the user picks it |
| Coming up with and consulting on plans and complex design decisions | Fable 5.2: Claude Code (`claudeAgent`, `claude-fable-5-2`, `effort: high`) and/or Astra: Codex (`codex`, `gpt-6.2-astra`, `reasoningEffort: high`) |
| Long-running or brute-force evidence work: repeated test or build runs, bisection, fuzzing, causal experiments that need many runs, production-data probes, multi-step reproductions, throwaway tests/scripts to prove a claim, and browser sessions | Sol: Codex (`codex`, `gpt-6.2-sol`) |
| Independent final verification of a substantial change, a second diagnosis when the cause stays uncertain or the first diagnosis did not hold, and side investigations that can run while the owner keeps working | Sol: Codex (`codex`, `gpt-6.2-sol`) |
| Independent review of a production change beyond a few obvious lines, including production-code correctness and design judgments | Sol: Codex (`codex`, `gpt-6.2-sol`, `reasoningEffort: high`) |
| Cybersecurity-sensitive plans and complex security-critical code review (overrides the general review route) | Mythos 5.2: Claude Code (`claudeAgent`, `claude-mythos-5-2`, `effort: high`) |
| Routine adversarial security review (overrides the general review route) | Daybreak Blue: Codex (`codex`, `gpt-daybreak-blue-latest`, `reasoningEffort: high`; CLI `codex -m gpt-daybreak-blue-latest`) |
| Creating and designing new UIs or substantial redesigns where visual and UX judgment adds value, including animations and transitions | Fable 5.2: Claude Code (`claudeAgent`, `claude-fable-5-2`, `effort: high`) |
| The single ship check when review rounds hand open items to the user ([review rounds](references/independent-review.md#run-review-rounds)) | Fable 5.2: Claude Code (`claudeAgent`, `claude-fable-5-2`, `effort: high`) |
| Extra cross-family perspective when another model family might spot something missed (used in `council`, not as primary coder or sole reviewer) | Grok 4.7: Grok (`grok`, `grok-4.7`, `reasoningEffort: high`) |

Use Fable sparingly because it is expensive. Limit its scope to planning/design consultation, design and
implementation that requires new visual/UX choices, and the ship check. Routine UI updates, bug fixes,
investigation, testing, screenshots, review and verification use the general routing above; touching a UI does not
route a phase or its descendants to Fable.

Sol's value is thoroughness on work that runs long anyway, throwaway proofs, and independence from the author of a
change: its review can judge production-code correctness and design, not just run empirical checks. When a Sol
thread hands production code to Gemini 4 Neon (or Opus 5.5 if chosen), the handoff carries the established cause,
the reproduction (a failing test in the repository's test layer where one fits, with its red run) and the
verification commands, so the remaining question is where and how to change production code. Exploration scripts
stay disposable. Turning one into shipped tooling, or applying an exploratory patch to production, is production
implementation and belongs to Gemini 4 Neon or Opus 5.5, which also own the production changes that follow from a
review.

The current thread remains the owner regardless of its model. Coordination, briefs and instruction or metadata
edits need no delegate. When a phase requires another model, delegate that bounded phase with its gate, evidence
and explicit ownership rather than asking the user to move threads. Reuse valid evidence across the handoff; do
not repeat investigation merely to change providers. While a delegate runs, continue independent work, such as
the parts of the change its result cannot alter; end the turn to wait only when nothing independent remains.

Resolve provider instances and exact model IDs from `orchestrator_capabilities`; always use the model's native
harness, not another one that happens to expose the same model (Sol in OpenCode or Opus in Antigravity is a
substitution). Honor task-specific provider/model/effort overrides for the roles they cover; selecting a composer
model alone does not override this role routing. If the required provider/model or delegation route is unavailable,
report the attempts and ask how to proceed before doing that phase. Do not silently substitute another model.
Continue independent work on available roles.

The one automatic substitution is a cybersecurity refusal: when a non-security model in any role refuses a phase
on cybersecurity grounds, retry that phase once, with the same brief, without asking: use Mythos 5.2
(`claudeAgent`, `claude-mythos-5-2`, `effort: high`) for sensitive plans or complex code and Daybreak Blue
(`codex`, `gpt-daybreak-blue-latest`, `reasoningEffort: high`) for routine checks. Record the refusal and the
model that completed the phase. If that security-enabled model refuses too or is unavailable, report the phase as
blocked and continue independent work; never reword the brief or switch models to get past a refusal.

## Execute and hand off

One owning thread coordinates the work and remains responsible for the final outcome. This workflow permits
bounded child tasks for evidence gathering, reproduction, implementation or independent verification within the
user's authorized task. Delegate when a fresh context or independent check is useful; do not require a new agent
for every step. Give implementation delegates explicit file/checkout ownership and prevent concurrent writers.
Apply the role routing above to every phase and descendant; discover provider instances and available model IDs
from the live host catalog rather than assuming the current provider or its native model list is sufficient.

Use delegated child tasks for phases. Separate top-level threads, persistent schedules and publication need the
user's request or an explicitly invoked workflow that authorizes them. In T3 use native delegation where supported
or `delegate_task`, retain task IDs and yield for async completion. Each new delegated review round is a new task
with the original brief, earlier findings, responses and unresolved objections; do not restart it by messaging
its backing child thread. For existing user-owned cooperating threads, keep one implementation owner and send
findings directly rather than asking the user to relay them.

Each handoff carries the goal and gate, authority/stop boundary, absolute checkout and artifact paths, base/current
revision, setup and exact commands, actual results, injections, unresolved claims and next action. Supply enough
raw evidence for an independent verifier to inspect it; a conclusion-only summary is insufficient. Keep stable
fixtures and expected outcomes available across revisions. Do not let an implementer redefine success to fit a fix;
a necessary fixture change must preserve the contract and have its sensitivity rechecked.

For an independent review, use the [review brief](references/independent-review.md): test the reading of the request,
the usefulness of the outcome, the design and concrete assumptions before code correctness. Give the reviewer
requirements and raw evidence so it can form its own assessment before reading the implementer's justification.
This supplies the review contract when a review is needed; it does not require a reviewer for every task.

Collect findings and judge each one and its proposed fix against the request, scope and codebase; then send valid
in-scope failures back to the implementation owner, and rerun affected gates without user relay. Review rounds are
budgeted and must converge: read [review rounds](references/independent-review.md#run-review-rounds) before
starting a second round. Ask about scope/product decisions and unachievable gates using the rule above. Reuse completed checks
when their code, inputs, environment and claim remain applicable; a changed revision invalidates affected evidence.

## Complete the requested outcome

Check the complete scenario after the individual pieces pass. Choose relevant interactions from the code:
persisted state, failure/retry, cancellation, concurrent attempts, old payloads or rolling deployment may need
verification. A unit test of one caller does not establish a multi-caller or asynchronous workflow invariant.
For running apps, services and CLIs, follow [runtime checks](references/runtime-checks.md): establish what code the
running process loaded, preserve the agreed checks in verifier briefs, and rerun any attempt interrupted by a
repair. Exercise plausible adjacent actions separately from acceptance requirements.

Before handing back, account for every required gate as passed, failed, blocked or pending, with commands/results
and revision where applicable. A required failed, blocked or pending gate prevents a completion claim. Report
synthetic versus original-scenario evidence, remaining unknowns and any user-approved limitation. Retain runnable
evidence needed for review/handoffs outside disposable setup; commit only useful production regression tests or
reproductions that belong in the requested deliverable. Do not delete the sole copy before a recipient can use it.

## Compose with other skills

This skill owns gates, blockers and handoffs. Consult other skills for their part without restarting this workflow:

- skill://diagnosing-bugs supplies reproduction seams and causal experiments when the cause is uncertain.
- skill://tdd supplies behavioral test design and the red/green implementation loop. Establish a reproduction
  first when needed; plan gates up front, then implement one verified behavior at a time rather than all tests first.
- skill://video-evidence extracts supplied recordings; it does not turn an observed symptom into a diagnosis.
- skill://research applies when a source-cited repository research note is requested, not to every evidence lookup.
- skill://pr owns requested publication; skill://babysit-pr owns GitHub CI/review waiting and readiness.
  Read-only reviews and description-only edits use existing evidence and do not authorize implementation.
- skill://sol-loop and skill://council run the review rounds from the review brief when the user asks for them.
- skill://own-change and skill://drive own their explicitly invoked execution/publication scope. Keep them manual;
  this skill neither invokes them implicitly nor grants commit, push, merge, deploy or production-mutation authority.

Repository policy supplies local contracts and checks. Do not waive a gate because another skill allows reporting
a limitation; use the blocker rule unless the user has already accepted that limitation for this task.

When changing these workflow instructions, use the [behavioral evaluations](evals/README.md) to check decisions
against realistic scenarios, alongside metadata and reference validation. These are bounded tabletop checks,
not live application verification and not an instruction to evaluate every ordinary implementation task.
