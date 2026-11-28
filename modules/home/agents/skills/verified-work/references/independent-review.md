# Brief an independent reviewer

Use this contract when the task, repository or risk calls for an independent review. Follow the
skill's model routing and the invoking workflow's authority; review alone authorizes no edits,
posting, approvals or publication. Keep small, obvious changes proportional.

Supply the original request, acceptance checks and their sources, settled user decisions,
absolute checkout and artifact paths, base/current revisions and dirty changes, relevant local
rules, runtime evidence and known limits. Name concrete assumptions as claims to falsify, such as
"all rows belong to the selected workspace" and "external IDs are unique within that workspace."
Keep the implementer's justification separate: ask the reviewer to form its own view first,
then assess that justification where it is useful context. Do not hide contrary evidence.

Ask it to judge in this order:

1. Does the goal faithfully interpret the request, and do the checks establish the outcome?
2. Does the outcome fit the user's actual workflow, including relevant negative paths?
3. Is the design a simple fit with the existing contracts and deployment constraints?
4. Which assumptions about input scope, identities, values, retries or existing state fail?
   Request a bounded aggregate query or contract evidence when that would settle a claim.
5. Is the implementation correct across changed and unchanged callers, permissions, persistence,
   failures and relevant concurrency? Inspect actual code and evidence rather than infer from CI.

For consequential design uncertainty, review the problem and design before investing in the
parts that depend on it. Reuse that context for the completed diff review; do not prescribe a
second model or an extra agent for every change.

Request evidence-backed findings with location, trigger, consequence and severity, plus what
remains unconfirmed. Missing evidence is an unknown, not an invented bug. A finding that narrows
an explicit user or stakeholder decision is a question for the owner/user, not an automatic fix.
Separate in-scope failures from suggestions that would expand the requested outcome.

The owner gives every finding a disposition: fixed with relevant verification, withdrawn with
evidence, outside scope with a reason, or awaiting a decision. Send valid failures directly to
the implementation owner and rerun affected gates. A review with no code findings does not waive
an unproven acceptance gate. Further rounds carry prior findings, responses and unresolved
objections using the host's delegation lifecycle.

## Run review rounds

Fix known issues, address outstanding PR comments and run the covering checks before the first round, so the
reviewer sees the current implementation; report missing or already failing checks in the brief. Fix the reviewed
change once: run `git status --short`, never stash, discard or include unrelated work, and take the base from
`git merge-base HEAD origin/<base-branch>` after `git fetch`. The change is base to working tree including untracked
files; use the same diff command in every round.

Each reviewer is read-only: it does not edit, commit, push, comment on PRs or start subagents. A reviewer handed a
round past five, with no user extension named in the brief, replies that the budget is exhausted and does not
review. Do not edit the reviewed paths while a round runs. A timeout, error or empty reply is not approval. Ask for a verdict, `APPROVE` or
`CHANGES`, and for findings with stable ids, each labeled:

- `blocker`: the intended case is wrong.
- `should`: a real bug callers will hit within the intended scope.
- `nit`: everything else, including other paths, rare cases, small performance costs, extra compatibility, and
  code, tests or guards the intent does not need.

Check every finding, its severity and its proposed fix yourself; a finding is a claim to judge, not an order.
Weigh it against the original request, the task's scope and how the surrounding code already works. Another path,
a rare case or a small cost is a nit whatever label it came with. A real finding does not make the reviewer's fix
the right one: before adding a guard, validation, lock, cache, helper or option, look for the change that removes
the problem, such as deleting or narrowing the code, moving the decision into the code that owns the value, or
replacing free text with a structured field. Fix agreed findings with the smallest such change. Disagree with
evidence (file:line, test, output). Decline out-of-scope findings and nits in one line and list them as
follow-ups. Do not agree just to end the loop.

Stop a review that does not converge. When two consecutive rounds raise new findings of the same kind in the same
component (another input a validator misses, another interleaving in one state machine), stop fixing instances:
patching cannot finish that design. Replace it with one that has no such cases, or take the design question to the
planning consult in the skill's routing or to the user; do not start another round on the patched design. When
fixes made during review have added more lines than the change had at round one, cut the change back before
another round, or stop and report both sizes.

Keep a ledger of id, severity and disposition across rounds. The budget is three rounds; extend it to five only
while an evidenced blocker or should stays open in security, permissions, data loss or state/concurrency, or when
the user asks. Start another round only when a blocker or should is open or behavior changed since the reviewer
last approved; comment, documentation and format-only fixes need none. A later round gets the original brief,
the ledger with responses and the change since the last round, and checks open ids and changed code only. Every
brief states the round number, the budget and any extension with its reason. Where a fix added a rejection or
guard, the brief asks the reviewer to probe valid inputs that must still pass, not only the input that must fail.

Stop when every reviewer approves the current behavior diff, no blocker or should is open and you have no concern
of your own. When an item stays disputed after two replies, or the budget ends, first run one ship check per review:
a read-only Fable task (Claude Code, `claudeAgent` / `claude-fable-5-2`) at `high` effort with the original brief,
the ledger with both sides of every open item, and the current diff. Ask it to call each open item `fix` (must change before this ships) or
`follow-up` (can ship as is) with a one-line reason, and to give an overall `SHIP` or `HOLD`. Then show both sides
of each item in two or three lines, with the ship check's call, and let the user decide. The ship check is advice,
not approval, and neither is an exhausted budget; if it fails or Fable is unavailable, say so and hand over without
it. Report the rounds, models, fixed and declined findings with reasons, and the diff size before and after.
