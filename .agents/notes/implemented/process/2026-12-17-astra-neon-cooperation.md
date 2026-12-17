# Agent Note: Astra and Neon model cooperation

Status: implemented

## Problem

After [dropping general model routing](2026-12-14-drop-general-model-routing.md), agent instructions had no default
cross-provider pairing, while `services.auto-review` and T3 Code helper slots still pointed at demoted models
(`gpt-6.2-sol`, `claude-haiku-5-5`). In practice, GPT-6.3 Astra and Gemini 4 Neon have complementary strengths:
Astra solves harder problems and judges review lists critically, while Neon is clearer as a code reviewer and more
persistent on iterative performance optimization, but too agreeable when handed another model's review list as the
implementation owner.

## Decision

Keep concrete model IDs centralized in [`AGENTS.md`](../../../../modules/home/agents/AGENTS.md) rather than
duplicating them across workflow skills, and align runtime defaults in T3 Code and `auto-review`:

- **Primary owner**: **GPT-6.3 Astra** (`codex`, `gpt-6.3-astra`, `reasoningEffort: high`) owns planning,
  implementation, and judging review findings.
- **Astra → Neon cooperation**: **Gemini 4 Neon** (`antigravity`, `gemini-4-neon`, `thought_level: xhigh`) takes
  cross-provider read-only reviews of Astra's work and stubborn iterative performance/optimization deep dives where
  Astra taps out early even in `persistent` mode. Keep Astra as the implementation owner so Neon is not steered into
  uncritically implementing low-value review items.
- **Unblocker**: **Claude Fable 5.2** (`claudeAgent`, `claude-fable-5-2`, `effort: high`) takes a single read-only
  unblocker pass when a thread or review loop stalls or circles.
- **Situational / out of rotation**: **Claude Opus 5.5** and **Fable 5.2** stay available for marathon refactors and
  extra review perspectives; **GPT-6.2 Sol**, **GPT-6.1 Terra**, **GPT-6 Luna**, **Grok 4.7**, **Gemini 4 Carbon**,
  **Claude Haiku 5.5**, and **Claude Sonnet 5.5** stay out of coding/review rotation (Sonnet 5.5 at `low` effort is
  used only for lightweight text/title/commit generation).
- **Workflow skills stay model-ID-free**: [`verified-work`](../../../../modules/home/agents/skills/verified-work/SKILL.md),
  [`independent-review.md`](../../../../modules/home/agents/skills/verified-work/references/independent-review.md),
  and [`worker-prompt.md`](../../../../modules/home/agents/skills/drive/references/worker-prompt.md) defer to
  `AGENTS.md`'s model-cooperation defaults. [`council`](../../../../modules/home/agents/skills/council/SKILL.md)
  keeps its explicit three-member table with Neon at `thought_level: xhigh`.
- **Runtime configs**: `services.auto-review` (`modules/home/agents/auto-review.nix` and `packages/auto-review`)
  switches its default reviewer from `codex` / `gpt-6.2-sol` / `high` to `antigravity` / `gemini-4-neon` / `xhigh`.
  T3 Code `settings.json` on Ceres and Vesta keeps `gpt-6.3-astra` (`high`) default and `gemini-4-neon` (`xhigh`)
  fallback, sets `textGenerationModelSelection` and `sourceControlWriterModelSelection` to `claudeAgent` /
  `claude-sonnet-5-5` (`effort: low`), sets `reviewGuideModelSelection` to `antigravity` / `gemini-4-neon`
  (`thought_level: high`), hides `gpt-6.2-sol` on `codex`, and cleans stale favorites and disabled `opencode`
  project overrides.

## Alternatives considered

- **Re-embed explicit model IDs across every workflow skill.** Brings back the multi-file churn that
  [2026-12-14-drop-general-model-routing.md](2026-12-14-drop-general-model-routing.md) removed.
- **Use Neon as default primary model with Astra reviewing.** Reverses the productive direction: Neon tends to
  accept and implement every item in another model's review list, bloating PRs.
- **Hide `claude-sonnet-5-5` in `providerModelPreferences.claudeAgent.hiddenModels`.** T3 Code checks `hiddenModels`
  when resolving model selections, so hiding Sonnet would invalidate `textGenerationModelSelection` and
  `sourceControlWriterModelSelection`.

## Consequences

- Future model swaps still touch only `AGENTS.md`, `council/SKILL.md`, and runtime defaults (`auto-review`, T3
  settings), not `verified-work`, `drive`, `own-change`, `meridian`, or `research`.
- Partially supersedes [Drop general model routing from agent instructions and skills](2026-12-14-drop-general-model-routing.md)
  by re-introducing centralized cooperation defaults in `AGENTS.md` while keeping downstream skills model-agnostic,
  native harnesses, and cybersecurity routing intact.
- Home Manager activation is required to deploy the updated `AGENTS.md`, skills, and `auto-review` defaults. Live
  `auto-review` UI overrides in `~/.local/state/auto-review/overrides.json` continue to win over Nix defaults until
  changed or cleared in the UI.
