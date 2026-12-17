---
name: pr
description: "Draft, create or update a pull request, including its title, body, repository requirements and T3 registration. Does not monitor CI or merge."
---

# Create or update a PR

Own PR publication and description updates. Read skill://write-as-sgiath before composing text in sgiath's name (present the work as his own; never add model or harness attribution). Use `CONTEXT.md` domain language when present. CI/review waiting belongs to skill://babysit-pr. Honor draft-only requests without publishing.

Consume skill://verified-work's gate results and blocker rules without restarting implementation. Before opening a ready PR or marking a draft ready, any unmet required gate needs sgiath's decision; an explicitly requested draft or description update may accurately record open blockers.

## 1. Repository policy and target

- Read repository steering, project-local PR skills, and the default PR template for every repository in a companion PR set. The template controls headings, checklists, and risk fields; without one, use **Summary**, **Evidence**, **Merge Danger**, and **Links**.
- Resolve repository, authenticated user, verified remote, head branch, and intended base (never assume `origin` or `main`/`master`).
- **Creation:** inspect commits and diff; check for an existing open PR on the exact head branch and reuse it (distinguish empty results from API errors; never silently revive a closed/merged PR). If committing/pushing is already authorized by the caller, finish commits via skill://conventional-commit and push explicitly with upstream tracking; otherwise ask before an unapproved commit or push.
- **Update:** read current description, diff, and head; update only requested metadata while preserving unrelated sections and draft status.

## 2. Write title and body

Lead with the concrete problem and resulting behavior, grounded in the final diff. Rewrite when later fixes change scope.

- **Title:** follow recent merged PR conventions (titles often become commit messages). Lead with the outcome, not the mechanism: `perf(server): cut websocket frame size by 70% with compression`, not `perf(server): negotiate permessage-deflate on the websocket`. Never open the body with a function/file inventory.
- **Summary:** 1–2 sentences on the trigger and resulting behavior. Add a small, readable Mermaid flowchart (for branches) or sequence diagram (for cross-component interactions) when it helps reviewers — use domain language and keep labels unclipped at normal PR width. A diagram explains behavior; it does not replace runtime screenshots/video.
- **Evidence:** cite actual runtime proof:
  - Visual/UI changes require embedded media (screenshot for static state; short video for transitions/interactions).
  - Behavior fixes cite the failing-before (unchanged baseline) and passing-after test/command and what it proves (report post-fix mutations as mutation checks, not failing-before runs).
  - Refactors cite existing tests or comparison output. State verification limits honestly; never invent runs.
- **Merge Danger:** follow the template's fields; otherwise state **Reversible** (whether revert undoes it, naming migrations, data writes, external effects, or deploy order) and **Impact** (what can break).
- **Links:** ticket links (`sc-<n>`) and companion PR dependencies with safe merge order.

### Capture and attach visual evidence

Inspect the diff for UI changes, including error, banner, empty, and dialog states. Run the final code and capture the actual interface (prefer T3 preview tools for browser work; device tools for native UI). Include enough surrounding context (before/after when helpful). Label simulated fixtures clearly; a fixture never waives a required live-service gate. If required capture or upload is blocked, ask under skill://verified-work and keep the description marked incomplete.

Keep evidence captures outside tracked git files; never commit them or link repo blob URLs. Upload via native `gh` attachments: write local references (`![After](./after.png)`) in the temporary body file and pass `--body-file /tmp/pr-body.md --attach ./after.png` on `gh pr create` / `gh pr edit` so `gh` replaces them inline with durable GitHub URLs. Verify the saved PR renders every image/video with zero leftover local paths.

## 3. Publish and register in T3

- Pass the multiline body via `--body-file` with explicit `--repo`, `--base`, and `--head`. Assign the authenticated user and apply required labels at creation. Check title, body, captions, and attachments for secrets or private details before posting.
- Open a non-draft PR once implementation and required verification are complete unless a draft was requested. After an ambiguous creation error, re-check for duplicates before retrying.
- **GraphQL rate limit fallback:** if `gh pr create` / `gh pr edit` fails on GraphQL quota (`gh api rate_limit --jq .resources.graphql`), create via REST (`gh api repos/<owner>/<repo>/pulls -f title=... -f head=... -f base=... -F body=@<file>`) and set assignee/labels via REST issues endpoints. `--attach` waits until reset.
- When T3 exposes `link_pull_request`, link the full URL immediately after creation (and every companion/stack layer). Call `list_thread_pull_requests` before finishing to catch missing links and report any linking failure.

Return the PR URL(s) (or drafted text for draft-only requests), concise summary, verification limits, and dependency order. Publication does not authorize merging, auto-merge, deploying, or babysitting.
