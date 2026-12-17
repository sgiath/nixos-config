---
name: catch-up
description: "Trigger ONLY when the user says 'catch up' or 'catch me up' (or invokes $catch-up / /catch-up)."
---

# Catch Up

Get sgiath back into flow on a stale or paused thread in 15 seconds, or clear it out if the work is no longer needed.

This invocation authorizes closing this thread's own GitHub PRs and obsolete issues, posting a teammate handoff comment (read skill://write-as-sgiath first), rebasing this task's branch with `--force-with-lease`, stopping task-started processes and thread-owned schedules, unwatching PRs, cleaning up obsolete thread-owned CrazyEgg inbox items, and settling the thread on **DROP**. Never merge or close a teammate's PR.

## 1. Check whether the work is still needed

Verify against live state rather than trusting old thread history:

- **PR / branch threads:** fetch latest `origin` in the real code repository (for CrazyEgg home-repo threads, use the companion checkout under `~/develop/crazyegg/<repo>`), and check live GitHub and the default branch:
  - Was our PR already merged or closed?
  - Does the problem still exist on the default branch (not fixed, removed, or obsoleted by newer architecture)?
  - Is a teammate already further along (merged fix or further-along open PR)?
  - Is it still significant enough to deserve sgiath's attention?
- **Non-PR threads** (CrazyEgg projects, Drive plans, Shortcut stories, Slack-blocked threads): check live Shortcut story state, linked Slack thread replies via Executor, CrazyEgg `projects/<slug>/README.md` / `tasks/` / `inbox/`, or Drive `plan-status`.

Choose **DROP** only when the evidence is clear. Choose **CONTINUE** when the work is still needed or borderline.

## 2A. DROP — close, notify, clean up, settle

1. **Close:** Close this thread's open PR(s) and obsolete issues we opened with a one-line reason (via skill://write-as-sgiath). If closing in favor of a teammate's *open* PR, leave the shared Shortcut story or issue open for their PR.
2. **Notify:** If closing in favor of a teammate's open PR, comment on their PR (via skill://write-as-sgiath) linking our closed PR and asking them to let sgiath know if theirs will not merge.
3. **Clean up:**
   - Delete or disable any `schedule_task` owned by this thread (`delete_scheduled_task` when thread-only) so stale ticks do not wake it later.
   - Call `unwatch_pull_request` for any PR watched by this thread in T3 Code.
   - Stop task-started processes and resources (dev servers, watchers, tunnels, preview tabs, temp DBs) strictly by recorded handle (task ID, PID after checking `/proc/<pid>/cmdline`, tab ID) — never by port, process name, or pattern.
   - Delete obsolete CrazyEgg inbox items owned by this thread (`~/develop/crazyegg/home/bin/inbox`). Leave shared data, unhandled items, and user-owned dirty worktree files untouched and note them.
4. **Settle:** If every close, comment, and cleanup succeeded, call `t3_thread_organize` with `settle` as your **last tool call** in T3 Code, then post a brief receipt. On any failure, report the blocker and leave the thread unsettled.

## 2B. CONTINUE — modernize and ELI5

1. **Modernize:**
   - For an open PR or clean local branch, run skill://modernize (checks base-branch drift for conceptual conflicts, inspects `git range-diff`, runs focused checks, and pushes with `--force-with-lease` only on `MODERNIZE`; stops before pushing on `REWORK` or `CLOSE`). Leave dirty user edits untouched (use a disposable worktree via skill://worktrunk if needed).
   - For non-PR, Drive, or CrazyEgg project threads, summarize live external state without rewriting git history.
2. **ELI5:** Leave the thread unsettled and summarize in plain English for a 15-second scan (no commit logs or diff play-by-play):
   - **What this is:** one sentence on the problem and why it still matters.
   - **Where it's at:** PR, Shortcut story, or project link; what is built; modernize/rebase status; and live CI, review, or external state.
   - **What's left:** 1–3 bullets on actual blockers or remaining work.
   - **Next step:** one concrete action or single decision, recommendation first.
