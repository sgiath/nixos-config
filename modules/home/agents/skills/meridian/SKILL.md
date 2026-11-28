---
name: meridian
disable-model-invocation: true
description: "Manual only: invoke $meridian or /meridian <Linear state project URL> to drive a full Meridian US state buildout end-to-end — Architect research & spec, Linear breakdown, $drive slices with Sol reviews and auto-merge, 100-pair Vertex-vs-register comparison, and Meridian Notion close-out."
---

# Meridian US State Buildout

Run ONLY when the user invokes `$meridian` or `/meridian <Linear state project URL>` in `/home/sgiath/develop/remote/neo-payroll/neo`. This skill orchestrates an entire US state buildout in `apps/meridian/` from Linear project link to Shipped, composing `skill://drive`, `skill://own-change`, `skill://verified-work`, and `skill://worktrunk`.

## Authorization and stop boundaries

Invoking `$meridian <project URL>` authorizes the driver thread to run autonomously through all five phases:

- Architect research requests, factual/scope-clear research plan approvals, and product spec publication.
- Linear ticket refinement, status transitions (`Done`), project updates (`In Development` → `Shipped`), and filing follow-up tickets for already-published next-year figures (e.g. `Meridian - <next-year> tax data`).
- Creating an unpublished local `$drive` plan under `.agents/plans/<yyyy-mm-dd>-meridian-<state>/` and state under `~/.local/state/drive/neo/<yyyy-mm-dd>-meridian-<state>/`.
- Launching T3 worker threads in worktrees on each slice's exact Linear branch from `origin/main`, running independent Sol reviews, opening MRs with `.gitlab/merge_request_templates/default.md`, requesting review from the 4 Meridian reviewers, resolving comments, arming squash auto-merge, cleaning up merged worktrees, and managing one 15-minute tick schedule.
- Fast-forwarding root `main` after all code MRs merge, loading TIGER boundaries + register into local `neo_dev`, running the 100-pair Vertex-vs-register comparison, and updating the Meridian Notion pages.

Stop and ask sgiath (pausing the tick schedule while waiting) ONLY for:

- Genuine legal/product gaps or escalations in Architect research or specs (never guess policy or invent defaults).
- A review comment that asks for a product decision or narrows an explicit decision of sgiath's or the spec.
- An unachievable acceptance gate, a closed unmerged MR, or a blocker outside this project.
- Legal/Tax ShipShape sign-off tickets (leave them open for sgiath; flag any stale figures in their description).

Never commit or publish `.agents/plans/` or `/tmp/<st>-arch/` (`mix neo.lint.verify_ai_resources` rejects markdown under `.agents/` outside skills).

## Model routing and tool access

Follow `skill://verified-work` with every model in its native harness:

- **Driver & slice workers:** Gemini 4 Neon (`antigravity`, `gemini-4-neon`, `thought_level: high`, `full-access`).
- **Independent MR review (every slice, before opening MR):** Sol (`codex`, `gpt-6.2-sol`, `reasoningEffort: high`). Settle each completed review thread with `t3_thread_organize` once findings are applied.
- **Complex new calculation-shape design (only when a state needs a new register shape/ADR):** Fable 5.2 (`claudeAgent`, `claude-fable-5-2`, `high`) or Astra (`codex`, `gpt-6.2-astra`, `high`).
- **Linear / Architect / Notion (`executor` MCP):** Call `executor` directly via `call_mcp_tool` when exposed in this harness. Only if `executor` is absent in the current harness, delegate those calls via `delegate_task` (`acp-mcp-call` if lazy) to `claudeAgent` (`claude-opus-5-5`, `effort: high`). Handle every Linear write's `resume` approval cleanly.
- **Vertex sandbox OAuth limit (10 tokens/day):** Always run live Vertex probes through `direnv exec /home/sgiath/develop/remote/neo-payroll/neo elixir devtools/vertex/vertex_api.exs` (reuses `~/.cache/vertex_api/`). Never run `logout`, never delete `~/.cache/vertex_api/`, and never run repeated `mix run` processes that hit `Meridian.Adapters.Vertex.Auth`.

## Phase 0 — Bootstrap and discovery

1. Read `/home/sgiath/.agents/local/neo.md` and `apps/meridian/AGENTS.md`.
2. Fetch `origin/main` (`git fetch origin main`).
3. Read the Linear project and every issue in it (titles, descriptions, states, `gitBranchName`, comments, labels, relations). Identify the state code (`<ST>`, `<st>`), research ticket, code tickets, Notion close-out ticket, and any ShipShape/legal ticket.
4. Search `apps/meridian/` for existing references to the state (`internal_taxes.csv`, `tax_agencies.csv`, `tax_collectors.csv`, `tax_type_mapper.ex`, `excluded_taxes.ex`, `accepted_differences.json`, `nightly_addresses.csv`, `explain_lookup_test.exs`, `state_readiness_test.exs`).
5. Run one live Vertex sandbox `geoAlign` probe on the state capitol via `devtools/vertex/vertex_api.exs` to see every raw tax name, rate, and wage base Vertex returns for the state.

## Phase 1 — Architect research and product spec

Follow the repository's `architect-knowledge` skill (`.agents/skills/architect-knowledge/SKILL.md`):

1. Search The Architect in scope `united-states-payroll` for existing published research entries and specs for `<State>` (current tax year).
2. Request any missing research tasks needed to cover the full state tax picture:
   - Payroll tax inventory and collecting authorities (SIT, SUI, local taxes/preemption, SDI/PFML, workers' compensation monopolistic vs private/extrahazardous rules, special assessments/fund splits).
   - SUI employer rates, wage base, new-employer default vs industry/none, and any next-year published figures.
   - FUTA credit-reduction status (prior and current tax year).
   - State payroll tax agencies, registration routes, portals, and contacts.
   - Withholding tables/allowances/supplemental rates/reciprocity/local taxes if the state levies them.
3. While Architect tasks run, schedule one interval check or timer (10–15 min) rather than spawning repeated polling subagents. Approve research plans only when scope-complete and factual; escalate any genuine legal or product gap to sgiath and pause waiting for an answer.
4. Once all research tasks are published, request the Architect product spec (`SPEC-united-states-payroll-XXXX v1`), resolve any escalations with sgiath, and once published with zero provisional items, save a local read-only copy to `/tmp/<st>-arch/<state>-spec.md`.
5. Update the Linear research ticket with the spec ID and entry IDs, and move it to `Done`.

## Phase 2 — Linear breakdown and local `$drive` plan

1. Inspect the published spec's decisions (`D1`..`Dn`) and refine or create the Linear tickets in the state's project (matching sibling shipped projects like Wyoming `P-NEOPOL-6643`, Indiana, South Carolina):
   - Typically 5 code slices (add withholding/local/new-shape slices before polygons when the state levies them):
     1. FUTA credit-reduction confirmation/rows
     2. Tax collectors & agencies (`tax_agencies.csv`, `tax_collectors.csv`, `SOURCES.md`)
     3. State taxes through Vertex (`internal_taxes.csv`, `tax_type_mapper.ex`, `excluded_taxes.ex`, `vertex_recording_jobs_<year>.json`, plus reference/backfill tables if applicable)
     4. In-house polygons & parity (`<state>_fixtures.ex`, `vertex_<state>_<year>.json`, `test/meridian/parity/<state>_test.exs`, misnamed-state placement test in `in_house_applicable_taxes_test.exs`, unauthored-state test re-pointing)
     5. Nightly comparison (`nightly_addresses.csv`, `docs/tax_flow.md`, nightly parity assertions; only add `accepted_differences.json` if Vertex genuinely sits outside the authored band)
   - Plus the Notion close-out ticket (no MR; owned by Phase 4).
   - If the spec cites already-published next-year figures (e.g. next year's SUI wage base) while keeping the current-year register row open-ended, file a linked follow-up ticket in `Meridian - <next-year> tax data` up front and note it on the Vertex/polygons tickets so reviewers don't have to ask.
2. Mark the Linear project `In Development`.
3. Create the local unpublished `$drive` index at `/home/sgiath/develop/remote/neo-payroll/neo/.agents/plans/<yyyy-mm-dd>-meridian-<state>/` following `skill://drive` (`plan.md` with `topic: meridian-<st>`, `parallel: 5`, `order: [...]`, and `NN-<slug>.md` per code slice with exact Linear `branch`, `linear_issue`, `blocked_by`, `deploy_gate: false`, `migration: false`).
4. Initialize `~/.local/state/drive/neo/<yyyy-mm-dd>-meridian-<state>/` with `answers/NN.md` (`No questions.` unless open questions remain), `gates/NN.md`, and `traps.md` seeded from [slice patterns](references/slice-patterns.md).

## Phase 3 — Autonomous drive loop (`skill://drive`)

Run `skill://drive` ticks with Meridian-specific rules from [slice patterns](references/slice-patterns.md):

1. **Launching slices:** For each eligible slice in `next` (up to `parallel: 5`, all `blocked_by` gates `passed`, `answers/NN.md` present):
   - Write `prompts/NN.md` combining `drive`'s `worker-prompt.md` with the slice's checklist and [slice patterns](references/slice-patterns.md).
   - Launch via `t3_thread_launch` (`antigravity`, `gemini-4-neon`, `thought_level: high`, `full-access`, `workspaceStrategy: {type: "worktree", baseRef: "origin/main", branch: "<exact linear branch>", startFromOrigin: true}`).
   - Confirm stored thread config with `t3_thread_configure`.
   - Record `gates/NN.md` (`pending`).
2. **Tick schedule (pause & resume):**
   - Keep at most one interval `schedule_task` per project, bound to this driver thread, `everyMs: 900000` (15 min), whose prompt runs one tick for the plan directory with the Meridian reviewer, lint, flaky-CI, auto-merge, and Phase 4 rules.
   - **Active work exists** (any worker running/preparing/watching an open MR, or tracking a `main` unblock MR for an approved MR dropped from the merge train): ensure the schedule is `enabled: true`.
   - **Nothing automated is running** (waiting only on sgiath for an escalation, closed-slice decision, or external human action): pause the schedule (`enabled: false`). Resume it (`enabled: true`) as soon as sgiath replies or work restarts.
   - **All code slices merged (`complete: true`):** delete the schedule (`delete_scheduled_task`) and enter Phase 4 immediately.
3. **On every tick:**
   - Run `plan-status <plan-dir>` first. If `"changed": false` and nothing is waiting on a `main` unblock MR, end the turn with minimal `No changes.` (Antigravity rejects empty assistant turns).
   - For every open MR: verify all 4 Meridian reviewers (`nelson.estevao`, `damian.debicki`, `andrei.calin`, `katarzyna.kobierska`) are assigned — add any missing via `glab mr update <iid> --reviewer +...`.
   - Settle completed Sol review threads with `t3_thread_organize` (`action: "settle"`) once findings are applied.
   - **Repo-wide `main` merge-train failure (e.g. `hex.audit` advisory):** If an approved, green MR is knocked off the merge train by an unrelated `main` break, do NOT push or rebase the MR (that resets approval). Track the `main` fix MR on ticks; once it merges to `main`, start a fresh merged-result pipeline (`glab api -X POST projects/remote-com%2Fneo-payroll%2Fneo/merge_requests/<iid>/pipelines`) and re-arm `glab mr merge <iid> --auto-merge --squash --yes`.
   - **When a slice merges:**
     1. Confirm its Linear issue is `Done` (move it if GitLab didn't auto-close it).
     2. Update `gates/NN.md` to `passed` with merge timestamp and squash commit.
     3. Remove its worktree (`wt remove <branch>`) and delete any leftover squash-merged local branch (`git branch -D <branch> || true`).
     4. Launch newly unblocked slices.
   - Always finish a changed tick with `plan-status <plan-dir> --record`.

## Phase 4 — 100-pair comparison and Meridian Notion close-out

Once all code slices (`01`..`NN`) are merged:

1. Fast-forward the root `main` checkout: `git fetch origin main && git merge --ff-only origin/main`.
2. Run the full 100-pair comparison using `.agents/skills/meridian-state-comparison/SKILL.md` (with sibling defaults: 100 pairs covering `<State>` + homes in all bordering US states):
   - Provide `ogr2ogr` on NixOS via `direnv exec . nix shell nixpkgs#gdal -c ...`.
   - Load `neo_dev` (on `NEO_POSTGRES_PORT=5434` via `.envrc`): `mix ecto.migrate`, `mix meridian.register.import`, `mix meridian.reference.import`, `mix meridian.polygons.layers`, and TIGER state/county (+ state places/school districts if needed for hub polygon counts).
   - Run `check_modules.exs` and `check_shapes.exs` BEFORE `compare_pairs.exs` (conserves the 10/day Vertex OAuth quota). If `compare_pairs.exs` lacks a renderer for the state's calculation shape, patch a scratch copy under `/tmp/<st>-cmp-scripts/` rather than dirtying `main`, and report the skill gap in Phase 5.
   - Check PEO registration database / agency coverage for the state as well.
   - Clean up any `.agents/skills/meridian-state-comparison/scripts/__pycache__/` afterwards.
3. Read the Notion close-out Linear ticket in full and update every required Meridian Notion page (matching recently shipped states' structure, counts, and tone), then read every updated page back to verify:
   - **🌐 Meridian** (hub table row, totals, By level table, Census note, and updated coverage map image)
   - **Meridian - supported taxes**
   - **Calculation methods** (add any calculation shape not yet documented)
   - **Meridian – What Needs to Stay Up to Date** (every figure with authoritative source URL + next-year ticket if filed)
   - **Meridian - taxes gaps** + new live comparison subpage (`Live address pairs — register vs Vertex, <State>, <YYYY-MM-DD>`)
   - **Meridian - tax collectors gaps** + new PEO/agency coverage subpage (`<State>: PEO registration database and agency coverage, <YYYY-MM-DD>`)
   - **Current state** status page
4. Comment on the Notion Linear ticket with all updated page URLs and comparison results, and mark it `Done`.
5. Update the Linear project: remove "Where it stands", post a closing update listing every MR, Notion work, follow-up tickets, and open gaps, and mark the project **Shipped**.
6. Inspect any ShipShape Legal & Tax checklist ticket in the project: do NOT close it; note it (and any stale figures in it) for sgiath.

## Phase 5 — Final gate, cleanup, and retro proposals

1. Write `~/.local/state/drive/neo/<yyyy-mm-dd>-meridian-<state>/final-gate.md` listing every merged MR, squash commit, comparison summary, Notion URLs, and open items.
2. Verify `git status --short` is clean (no stray `__pycache__` or modified files in root `main`), no state worktrees or local branches remain, no tick schedule remains, and helper threads are settled.
3. Read `traps.md` and propose concrete fixes (per `skill://retro`) for any new recurring trap or skill/tooling gap alongside the final delivery summary.
