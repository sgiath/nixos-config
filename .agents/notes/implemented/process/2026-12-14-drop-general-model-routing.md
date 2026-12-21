# Agent Note: Drop general model routing from agent instructions and skills

Status: implemented

## Problem

Pinning specific models to every workflow role across [`AGENTS.md`](../../../../modules/home/agents/AGENTS.md),
[`verified-work`](../../../../modules/home/agents/skills/verified-work/SKILL.md) and downstream skills (`drive`,
`own-change`, `research`, `meridian`, `sol-loop`, `council`) required editing a dozen instruction files whenever
new models shipped or model preferences shifted.

## Decision

Remove general and planning/design model routing (Gemini 4 Neon, Opus 5.5, Sol, Fable 5.2, Astra, Grok 4.7) from
`AGENTS.md` and shared skills, keeping only the pieces that do not churn across routine work or have a dedicated
role:

- **Native harnesses stay** in `AGENTS.md`: OpenAI in Codex, Anthropic in Claude Code, Gemini in Antigravity, Grok
  in Grok.
- **Cybersecurity routing stays** in `AGENTS.md` and
  [`review-upstream-workarounds`](../../../../.agents/skills/review-upstream-workarounds/SKILL.md): Mythos 5.2
  (`claudeAgent`, `claude-mythos-5-2`) for security-sensitive plans and complex security-critical reviews, and
  Daybreak Blue (`codex`, `gpt-daybreak-blue-latest`) for routine adversarial security reviews and refusal retries.
- **Delegation stays model-agnostic** in `verified-work`, `drive`, `own-change`, `research` and `meridian`: the
  current thread handles short reading, diagnosis, red tests and quick checks directly; bounded subagents take
  long-running evidence work, parallel angles, independent verification and independent read-only reviews. Explicit
  user provider, model or effort choices still carry through to descendants.
- **Review loops drop the extra ship check**: when review rounds hit budget or stay disputed, stop and hand both
  sides of each open item directly to sgiath.
- **`sol-loop` is removed** (alongside `self-review` and `whiteboard` removed in the same cleanup).
- **`codebase-design`, `tdd` and `diagnosing-bugs` are removed** after a 30-day ClickHouse archive audit
  (`2026-11-14`–`2026-12-14`, 4,454 sessions) showed `codebase-design` had 9 loads (0 reference reads, glossary
  ignored), `tdd` had 99 loads (75% pre-Nov-20 phase-routing artifacts, 1 reference read, core rule already
  enforced by `AGENTS.md`), and `diagnosing-bugs` had 58 loads (100% Codex/OpenCode, 74% triage overlap, 0
  `bisect`/`hitl-loop` uses). The useful test-seam/tautology rules and secret-redaction note are folded directly
  into `AGENTS.md` and `verified-work`.
- **`research` becomes manual-only** (`disable-model-invocation: true`) so delegated triage subagents stop
  reflexively loading it when no repository research note is requested (27/37 loads wrote a note; 10/37 were
  mis-triggers).
- **`verified-work`'s trigger description is narrowed** to owning threads so short delegated subagents with an
  explicit brief stop reflexively re-reading `SKILL.md` on Tool Call #1 (Codex read it 2,179 times across 1,290
  sessions, 79.4% on Turn 1).
- **`council` keeps its explicit three-member table** (`gpt-6.3-astra`, `claude-fable-5-2`, `gemini-4-neon`) as
  the one skill whose purpose is multi-provider comparison, with prose updated from four members to three.

## Alternatives considered

- **Keep Fable/Astra routing in `AGENTS.md` while dropping Neon/Opus/Sol.** Still requires updating `AGENTS.md`
  and ship-check instructions on every frontier release.
- **Replace `sol-loop` with a model-agnostic `review-loop` skill and remove hardcoded models from `council`.**
  `verified-work`'s independent-review contract already covers budgeted review rounds without a separate skill,
  and `council` is simpler to invoke with explicit default members.
- **Drop cybersecurity model routing too.** Cybersecurity-enabled models have distinct refusal policies that
  ordinary models cannot substitute for.

## Consequences

- Routine model upgrades only touch `council`'s table (if desired) and Nix/runtime configs (`cliproxy-models.nix`,
  `auto-review.nix`, `hermes-agent.nix`), not general agent instructions or workflow skills.
- Supersedes the general, Fable/Astra and Grok role routing in
  [Native harnesses and updated model routing](2026-11-23-native-harnesses-and-model-routing.md) and the Opus/Sol
  pairing in [Opus does its own short work, Sol takes long and independent work](2026-11-18-opus-sol-routing.md);
  native-harness rules and the short-work-in-thread vs long-work-delegation split remain active.
- Partially superseded by [Astra and Neon model cooperation](2026-12-17-astra-neon-cooperation.md), which restores
  centralized Astra/Neon/Fable cooperation defaults in `AGENTS.md` while keeping downstream workflow skills
  model-ID-free.
- On 2026-12-21, [shared instructions](../../../../modules/home/agents/AGENTS.md) and the
  [upstream review skill](../../../skills/review-upstream-workarounds/SKILL.md) superseded the split security
  routing above. All security reviews and permitted refusal retries now use Mythos 5.2 through Claude Code.
- Home Manager activation is required to update installed copies of `AGENTS.md` and skills.
