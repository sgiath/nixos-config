---
name: own-change
description: "Trigger ONLY when the user says 'own-change', invokes $own-change / /own-change, or explicitly asks to own a change end-to-end through PR readiness (or merge in merge mode)."
---

# Own a change through merge readiness

Run ONLY when explicitly invoked (`$own-change`, `/own-change`, or a direct request for `own-change`). Never auto-trigger for generic implementation, bug-fix, commit, or PR requests.

This invocation authorizes creating a task worktree/branch, implementing the change, committing, pushing, publishing PRs via skill://pr, and running skill://babysit-pr until merge-ready. It does not authorize merging, enabling auto-merge, deployment, destructive cleanup, unrelated edits, or bypassing protections. [Merge mode](#merge-mode) adds merging when explicitly requested.

Assume sgiath is not watching the thread. Decide non-blocking details sensibly and list them in Delivery. To ask sgiath anything, use the harness question tool (`AskUserQuestion` in Claude Code, `request_user_input` in Codex, `ask_question` in Antigravity) with the PR link, blocker, and options (recommendation first); unwatch task PRs before asking. If no question tool is available or returns no answer, leave PRs open and unmerged and lead the final message with the question.

Use skill://verified-work for acceptance gates, runtime checks, handoffs, and blockers throughout. Do not start a second plan per phase; stop dependent work (including publication as complete) if a required gate cannot be met.

## 1. Establish scope and isolate work

- Resolve the requested behavior, acceptance gates, and stop boundary before editing. If no change was supplied, ask rather than inventing scope.
- Inspect repo, branch, dirty state, remotes, and base. Preserve unrelated user changes; never stash, reset, or clean the main checkout.
- Reuse an existing task worktree from T3, Drive, or an earlier turn after verifying branch/base and ownership. Otherwise isolate from the verified remote default branch (or local parent for a stack):
  - **Home repository** (e.g. `~/develop/crazyegg/home`, where code lives in sibling repos): keep this thread in the home repo, create the companion checkout with skill://worktrunk (`wt switch --create <branch> --base <base> --no-cd --format json`), and pass its absolute path to every command and delegate.
  - **Code repository in T3** (root checkout): inspect `t3_worktree_status`, then call `t3_worktree_handoff` (`startFromOrigin: true` for upstream base, `false` for a local stack parent) as the last tool call of the turn with a continuation prompt carrying scope, gates, and remaining steps. If already bound to a different task, report the conflict instead of creating a shell worktree.
  - **Outside T3 or companion repos:** use skill://worktrunk (`wt switch --create ...`).
- Verify repo setup, direnv, ignored config, dependencies, and caches independently; do not assume another tool's hooks ran.
- Keep durable task state in CrazyEgg's `work-state` record (or a short untracked working record elsewhere); reuse an invoking Drive plan's state instead of duplicating it.

## 2. Implement, verify, and review

- Follow repo patterns and domain skills; migrate every affected caller, config, schema, and companion repo. Keep changes direct and scoped.
- Follow skill://verified-work and its [runtime checks](../verified-work/references/runtime-checks.md): real red run against unchanged baseline before implementing, observable behavior checks at public seams, actual UI checks (prefer T3 preview tools for browser work), and confirmed loaded code in running processes.
- Update in-scope docs/generated artifacts and remove throwaway setup. Commit only useful production regression tests.
- Before publication, obtain an independent read-only review for any production change beyond a few obvious lines using verified-work's [review brief](../verified-work/references/independent-review.md). Give every finding a disposition and recheck affected gates.

## 3. Commit, publish, and babysit

- Read skill://conventional-commit and commit all intended task work in coherent commits (never secrets, caches, or unrelated edits).
- Call skill://pr to publish or update every required PR and companion PR, passing the verified worktree, branch/base, verification evidence, and companion order.
- Outside merge mode, disable auto-merge and remove the PR from any merge queue before pushing; report if either was active.
- Run skill://babysit-pr on every task PR and companion until the finish gate passes. In T3, watching and ending the turn is a waiting state; resume from recorded PRs on wakes rather than recreating worktrees or PRs.

## WIP on pushback

If a task PR is open and sgiath pushes back in any way (disagrees, asks for changes, or questions the diff), mark it WIP immediately before investigating or editing:

1. Convert to draft (`gh pr ready --undo`) and prefix the title with `WIP:`.
2. Confirm auto-merge is off and the PR is not in a merge queue. (If already merged or closed, stop and report immediately.)
3. Keep draft + `WIP:` while iterating or if handing back unresolved. Once fixed and pushed, remove `WIP:` and mark ready (`gh pr ready`) so CI and reviewers run before resuming babysitting.

## Merge mode

Applies only when the invocation explicitly requests merging (e.g. `$own-change merge <task>`). Additionally authorizes merging the task's GitHub PRs once skill://babysit-pr's finish gate passes and `--force-with-lease` on the task branch after rebase. Still never authorizes deployment, `--admin`, self-approval, closing PRs, or pushing to the default branch.

Immediately before each merge, `git fetch`, re-fetch the PR, and confirm the finish gate on the current head (not `BEHIND`/`DIRTY`, and no newer base commits touching PR files; otherwise rebase, push, and babysit again). Use the repository's normal merge method; wait for merge queues/auto-merge to show merged. Merge companion PRs in order; stop and ask if a deploy is required between merges or a required human approval is missing.

## Delivery

Return PR URL(s), worktree/branch, concise change summary, verification/CI result, review status, merge readiness (and merge commit in merge mode), decisions made, and any blocker needed to resume. Leave worktrees available and, outside merge mode, leave PRs open for sgiath.
