---
name: pr
description: "Draft, create or update a pull request, including its title, body, PR artifacts, repository requirements and T3 registration. Hand new CrazyEgg task PRs to babysit-pr for checks, eligible non-production auto-merge, and post-merge Terraform applies."
---

# Create or update a PR

Own PR publication, description updates, and GitHub PR artifacts. Read skill://write-as-sgiath before composing text in sgiath's name (present the work as his own; never add model or harness attribution). Use `CONTEXT.md` domain language when present. CI/review waiting belongs to skill://babysit-pr. Honor draft-only requests without publishing.

Consume skill://verified-work's gate results and blocker rules without restarting implementation. Before opening a ready PR or marking a draft ready, any unmet required gate needs sgiath's decision; an explicitly requested draft or description update may accurately record open blockers.

## 1. Repository policy and target

- Read repository steering, project-local PR skills, and the default PR template for every repository in a companion PR set. The template controls headings, checklists, and risk fields; without one, use **Summary**, **Evidence**, **Merge Danger**, and **Links**.
- Resolve repository, authenticated user, verified remote, head branch, and intended base (never assume `origin` or `main`/`master`).
- Before an authorized push, map changed files to the repository’s CI jobs and run their applicable static checks
  on the final revision, including formatting, lint and version checks against the intended base. Recheck after
  fixes. Reuse passing results for the same inputs. Surface any unavailable required check before pushing.
- **Creation:** inspect commits and diff; check for an existing open PR on the exact head branch and reuse it (distinguish empty results from API errors; never silently revive a closed/merged PR). If committing/pushing is already authorized by the caller, finish commits via skill://conventional-commit and push explicitly with upstream tracking; otherwise ask before an unapproved commit or push.
- **Update:** read current description, diff, and head; update only requested metadata while preserving unrelated sections and draft status.

## 2. Write title and body

Lead with the concrete problem and resulting behavior, grounded in the final diff. Rewrite when later fixes change scope. Keep the PR body self-contained — GitHub Pull Request Artifacts are an opt-in Feature Preview and do not appear in notifications, CLI views, or T3 previews.

- **Title:** follow recent merged PR conventions (titles often become commit messages). Lead with the outcome, not the mechanism: `perf(server): cut websocket frame size by 70% with compression`, not `perf(server): negotiate permessage-deflate on the websocket`. Never open the body with a function/file inventory.
- **Summary:** 1–2 sentences on the trigger and resulting behavior. Add a small, readable Mermaid flowchart (for branches) or sequence diagram (for cross-component interactions) when it helps reviewers — use domain language and keep labels unclipped at normal PR width. A diagram explains behavior; it does not replace runtime screenshots/video.
- **Evidence:** cite actual runtime proof concisely and link any published PR artifacts:
  - Visual/UI changes require embedded media (primary screenshot for static state; short video for transitions/interactions).
  - Behavior fixes cite the failing-before (unchanged baseline) and passing-after test/command and what it proves (report post-fix mutations as mutation checks, not failing-before runs).
  - Refactors cite existing tests or comparison output. State verification limits honestly; never invent runs.
- **Merge Danger:** follow the template's fields; otherwise state **Reversible** (whether revert undoes it, naming migrations, data writes, external effects, or deploy order) and **Impact** (what can break).
- **Links:** ticket links (`sc-<n>`) and companion PR dependencies with safe merge order.

### Capture and attach visual evidence

Inspect the diff for UI changes, including error, banner, empty, and dialog states. Run the final code and capture the actual interface (prefer T3 preview tools for browser work; device tools for native UI). Include enough surrounding context (before/after when helpful). Label simulated fixtures clearly; a fixture never waives a required live-service gate. If required capture or upload is blocked, ask under skill://verified-work and keep the description marked incomplete.

Keep evidence captures outside tracked git files; never commit them or link repo blob URLs. Upload via native `gh` attachments: write local references (`![After](./after.png)`) in the temporary body file and pass `--body-file /tmp/pr-body.md --attach ./after.png` on `gh pr create` / `gh pr edit` so `gh` replaces them inline with durable GitHub URLs. Verify the saved PR renders every image/video with zero leftover local paths.

## 3. Publish PR and register in T3

- Pass the multiline body via `--body-file` with explicit `--repo`, `--base`, and `--head`. Assign the authenticated user and apply required labels at creation. Check title, body, captions, and attachments for secrets or private details before posting.
- Open a non-draft PR once implementation and required verification are complete unless a draft was requested. After an ambiguous creation error, re-check for duplicates before retrying.
- **GraphQL rate limit fallback:** if `gh pr create` / `gh pr edit` fails on GraphQL quota (`gh api rate_limit --jq .resources.graphql`), create via REST (`gh api repos/<owner>/<repo>/pulls -f title=... -f head=... -f base=... -F body=@<file>`) and set assignee/labels via REST issues endpoints. `--attach` waits until reset (`gh pr-artifact` uses REST directly).
- When T3 exposes `link_pull_request`, link the full URL immediately after creation (and every companion/stack layer). Call `list_thread_pull_requests` before finishing to catch missing links and report any linking failure.

## 4. Publish PR artifacts

Use GitHub PR artifacts (`gh pr-artifact`) intentionally whenever a PR has supporting proof or review structure richer than a few lines in the description — skip them only for trivial PRs (typos, single-line bumps, tiny obvious fixes).

- **Visual evidence (`generic` Markdown, e.g. `visual-evidence`):** full before/after screenshot galleries, edge states (error, empty, banner, dialog, responsive), captions, and walkthrough recordings via `--attach` (up to 50 files; images PNG/JPG/GIF/WebP/SVG ≤ 10 MiB; videos MP4/MOV/WebM ≤ 100 MiB, server limits may be lower; a standalone `![](./demo.mp4)` paragraph renders as an inline video player). Still embed 1–2 headline visuals inline in the PR body for reviewers without the preview.
- **Verification reports (`generic` Markdown, e.g. `verification`):** full reproduction commands, failing-before vs passing-after outputs, dry-run/local-write row and side-effect checks, or refactor comparison transcripts — keeps the PR body's **Evidence** section crisp while pinning complete runnable proof to the tested commit.
- **Interactive walkthroughs and benchmarks (`embedded_html`, e.g. `walkthrough`, `benchmarks`):** guided code tours for complex multi-file or architectural changes (grouped by flow/concept rather than alphabetical diff), interactive before/after performance/benchmark charts, or filterable impact/migration matrices. Write a single self-contained `.html` file with inline CSS/JS/SVG, zero external CDN or network requests, and dark mode (matching `sgiath.dev` or honoring `prefers-color-scheme`). `--attach` is not supported for `embedded_html`.

Publishing rules:

- Publish once the PR exists using explicit `--repo` (or the PR URL), a stable semantic `--name`, and `--body-file` (`gh pr-artifact publish <pr-url> --name verification --body-file /tmp/verification.md [--attach ...]`). Stable names update in place as new versions; artifact name and type (`generic` vs `embedded_html`) cannot change after creation.
- Pin `--commit` to the full 40-character lowercase SHA actually verified (omitting `--commit` pins to the current PR head). Use `--commit ''` only for commit-independent guides, never to hide stale runtime proof.
- Apply skill://write-as-sgiath to every artifact: plain direct writing in sgiath's voice, no model or harness attribution, no council scoreboards or internal review ledgers, and check all text, HTML, and attachments for secrets or private details.
- Link published artifact URLs (`<pr-url>/artifacts/<number>`) from the PR body's **Evidence** or **Summary** section. On a new PR, create the PR, publish its artifacts, then update the body to add the links; on an existing PR, publish artifacts first and include their links in the body edit.
- Check both exit status and piped output (`status\tnumber\tname\tsource\treason`). Partial attachment failures still save the artifact and exit non-zero — inspect before retrying to avoid duplicate uploads. Verify Markdown artifacts contain zero leftover local paths.
- On PR updates, inspect `gh pr-artifact list <pr-url> --commit all` and refresh or delete artifacts affected by scope/behavior changes.
- **Fallback:** if `gh pr-artifact` is unavailable or the host/repo rejects PR artifacts (non-GitHub, GHES, preview disabled), keep essential evidence in the PR body and report the limitation rather than blocking publication unless an artifact was explicitly requested.

## 5. Hand off new CrazyEgg PRs

For a task-owned `CrazyEggInc` PR you just created, record its URL, head, intended base and dependency order in the task context. When the PR is tied to a Shortcut story and ticket updates are authorized, check the story via Executor (`~/develop/crazyegg/home/wiki/processes/ticket-and-slack-updates.md`): assign sgiath with `owner_ids_add: ["me"]` without removing teammates, move it to `In Progress` or `Testing/Review` if GitHub integration did not, and add a brief skill://write-as-sgiath comment if useful context is missing from the story. After publishing evidence, continue through skill://babysit-pr for checks, review feedback, eligible non-production auto-merge, and (for PRs that change Terraform) post-merge Terraform apply once merged. If already babysitting, return to that loop. A requested draft, explicit manual hold, publication-only request, reused PR or metadata edit grants no merge or apply authority. Never enable auto-merge at creation.
Production- and infrastructure-affecting PRs stop at merge-ready for sgiath to merge unless merge/auto-merge was explicitly authorized for the task; keep the merge watch active only when a post-merge Terraform apply is needed. Record any instruction or decision that imposes a manual, publication-only, or no-apply hold.

Return PR and artifact URLs, verification limits, dependency order and actual merge, watch, or Terraform apply state. App, service, and script deployments require separate authorization (and for other repositories publication alone ends here).
