---
name: modernize
description: "Trigger when the user asks to modernize or rebase an aging PR or branch (or invokes $modernize / /modernize). Also invoked by catch-up."
---

# Modernize

Modernize the idea, not just the branch. A clean rebase does not prove the PR still belongs.

## Guardrails

- Resolve the real code repository and checkout (for CrazyEgg home-repo threads, work in the companion repository under `~/develop/crazyegg/<repo>`). Use a disposable worktree (skill://worktrunk) if the active checkout is dirty or in use; never stash, reset, or discard user edits.
- Modernizing authorizes rebasing and updating the PR branch with `--force-with-lease=<branch>:<pre-rebase-sha>` only. Never merge, close, retarget, or post unasked PR comments (use skill://write-as-sgiath if asked).

## Check intent and drift

Fetch the latest base and PR head, record the exact pre-rebase head SHA, and read the PR's goal, reviews, and full diff. Inspect commits and merged/open PRs on the base branch since divergence for conceptual conflicts:

- Was the problem already solved or replaced?
- Did APIs, types, schemas, migrations, or ownership boundaries change?
- Was the touched code deleted, moved, or intentionally simplified?
- Would landing this restore old behavior or create two ways to do the same thing?

## Choose a disposition before pushing

- **MODERNIZE:** Goal and shape still fit. Rebase onto fetched base, resolve conflicts preserving intent and newer invariants (reassess if a conflict reveals an architecture clash), inspect `git range-diff` and the final diff, run focused checks for the touched area, and push with `--force-with-lease`. Check `gh pr-artifact list <pr-url> --commit all` after pushing: rebasing changes the head SHA and hides commit-pinned artifacts from the default tab, so refresh affected artifacts via skill://pr when checks re-run or report stale artifacts explicitly.
- **REWORK:** Goal still holds, but a mechanical rebase preserves the wrong design. Explain the smallest credible rewrite and stop before pushing unless rework was asked.
- **CLOSE:** Superseded, obsolete, or not worth the cost. Cite concrete evidence and stop. Do not rebase or close without permission (unless invoked under skill://catch-up DROP authority).

## Report

Lead with `MODERNIZE`, `REWORK`, or `CLOSE` and the reason. Include clickable PR link, meaningful base-branch changes or conceptual conflicts, rebase/push and check results, and any remaining decision or unverified gap.
