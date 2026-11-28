"""Mock subprocess boundary for GitLab and GitHub approval handling."""

import json
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from auto_review.forge.base import ApprovalRetry, ApprovalRevokeFailed, ApprovalStale, ForgeError
from auto_review.forge.github import GitHub
from auto_review.forge.gitlab import GitLab
from auto_review.proc import CommandError
from tests.fakes import BASE, HEAD, change

START = "s" * 40
TARGET_TIP = "t" * 40
NEW_HEAD = "c" * 40
NEW_BASE = "d" * 40
NEW_START = "e" * 40

# Real wrapped stderr shape emitted by glab api on GitLab's diff_changed_since_head? 409.
DIFF_CHANGED_ERR = (
    'glab api --method POST … exited 1: {"message": "Merge request diff changed since a version with this SHA. '
    'Approve after the next push, or without the SHA after reviewing the current diff."}\n'
    "glab: Merge request diff changed since a version with this SHA. Approve after the next push, or without the "
    "SHA after reviewing the current diff. (HTTP 409)"
)
HEAD_MISMATCH_ERR = (
    f'glab api --method POST … exited 1: {{"message": "SHA does not match HEAD of source branch: {NEW_HEAD}"}}\n'
    f"glab: SHA does not match HEAD of source branch: {NEW_HEAD} (HTTP 409)"
)
UNAUTH_ERR = 'glab api --method POST … exited 1: {"message": "401 Unauthorized"}\nglab: 401 Unauthorized (HTTP 401)'


def gitlab_mr(
    *,
    iid=7,
    state="opened",
    sha=HEAD,
    base_sha=BASE,
    start_sha=START,
    diff_head_sha=None,
    target="main",
    source="feature",
    diff_refs=None,
    detailed_merge_status="mergeable",
    merge_status="can_be_merged",
):
    refs = (
        diff_refs
        if diff_refs is not None
        else {"head_sha": diff_head_sha if diff_head_sha is not None else sha, "base_sha": base_sha, "start_sha": start_sha}
    )
    return {
        "iid": iid,
        "project_id": 101,
        "source_project_id": 101,
        "target_project_id": 101,
        "source_branch": source,
        "target_branch": target,
        "title": "Fix calculation",
        "web_url": f"https://forge.invalid/{iid}",
        "author": {"username": "alice"},
        "state": state,
        "draft": False,
        "labels": ["backend"],
        "sha": sha,
        "head_pipeline": {"status": "success"},
        "reviewers": [{"username": "sgiath"}],
        "diff_refs": refs,
        "detailed_merge_status": detailed_merge_status,
        "merge_status": merge_status,
        "description": "",
    }


def gitlab_change(**fields):
    item = change(diff_refs={"base_sha": BASE, "start_sha": START, "head_sha": HEAD})
    return replace(item, **fields)


class GitLabApprovalTest(unittest.TestCase):
    def _runner(
        self,
        *,
        mr_reads,
        approvals=None,
        source_tips=None,
        target_tips=None,
        merge_bases=None,
        approve_pinned=None,
        approve_unpinned=None,
        unapprove=None,
        number=7,
    ):
        """Scripted `glab api` runner; records every command and JSON payload."""
        calls = []
        mr_iter = iter(mr_reads)
        approvals_iter = iter(approvals if approvals is not None else [{"approved_by": []}])
        source_iter = iter(source_tips if source_tips is not None else [HEAD, HEAD])
        target_iter = iter(target_tips if target_tips is not None else [TARGET_TIP, TARGET_TIP])
        mb_iter = iter(merge_bases if merge_bases is not None else [BASE, BASE])

        def next_or_raise(iterator, wrapper=None):
            item = next(iterator)
            if isinstance(item, Exception):
                raise item
            return json.dumps(wrapper(item) if wrapper else item)

        def fake_run(cmd, **kwargs):
            payload = json.loads(Path(cmd[cmd.index("--input") + 1]).read_text()) if "--input" in cmd else None
            calls.append((cmd, payload))
            if cmd[:2] != ["glab", "api"]:
                raise AssertionError(f"expected glab api, got: {cmd}")
            if "--method" in cmd:
                endpoint = cmd[cmd.index("--method") + 2]
                if endpoint.endswith(f"/merge_requests/{number}/approve"):
                    if payload and payload.get("sha"):
                        if isinstance(approve_pinned, Exception):
                            raise approve_pinned
                        return json.dumps(approve_pinned or {"approved": True})
                    if isinstance(approve_unpinned, Exception):
                        raise approve_unpinned
                    return json.dumps(approve_unpinned or {"approved": True})
                if endpoint.endswith(f"/merge_requests/{number}/unapprove"):
                    if isinstance(unapprove, Exception):
                        raise unapprove
                    return json.dumps(unapprove or {"approved": False})
                raise AssertionError(f"unexpected POST endpoint: {endpoint}")
            endpoint = cmd[2]
            if endpoint == "user":
                return json.dumps({"username": "sgiath"})
            if endpoint.endswith(f"/merge_requests/{number}/approvals"):
                return next_or_raise(approvals_iter)
            if endpoint.endswith(f"/merge_requests/{number}"):
                return next_or_raise(mr_iter)
            if "/repository/branches/feature" in endpoint:
                return next_or_raise(source_iter, lambda sha: {"name": "feature", "commit": {"id": sha}})
            if "/repository/branches/main" in endpoint:
                return next_or_raise(target_iter, lambda sha: {"name": "main", "commit": {"id": sha}})
            if "/repository/merge_base?" in endpoint:
                return next_or_raise(mb_iter, lambda sha: {"id": sha})
            raise AssertionError(f"unexpected GET endpoint: {endpoint}")

        return calls, fake_run

    def _posts(self, calls, suffix):
        return [(c, p) for c, p in calls if "--method" in c and c[c.index("--method") + 2].endswith(suffix)]

    def _recorder(self):
        events = []
        return events, lambda action, value=None: events.append((action, value))

    def test_409_diff_changed_rechecks_live_refs_and_approves_without_sha(self):
        forge = GitLab()
        events, on_unpinned = self._recorder()
        calls, fake_run = self._runner(
            mr_reads=[gitlab_mr(), gitlab_mr(), gitlab_mr(), gitlab_mr()],
            approve_pinned=CommandError(DIFF_CHANGED_ERR),
        )
        with patch("auto_review.forge.gitlab.run", side_effect=fake_run):
            note = forge.approve("team/service", gitlab_change(), on_unpinned=on_unpinned)
        self.assertTrue(note)
        approves = self._posts(calls, "/merge_requests/7/approve")
        self.assertEqual([p for _, p in approves], [{"sha": HEAD}, {}])
        self.assertEqual(self._posts(calls, "/merge_requests/7/unapprove"), [])
        self.assertEqual([a for a, _ in events], ["pending"])
        self.assertEqual(events[0][1].head_sha, HEAD)
        unpinned_idx = next(i for i, (c, p) in enumerate(calls) if p == {} and "/approve" in " ".join(c))
        source_reads = [i for i, (c, _) in enumerate(calls) if "/repository/branches/feature" in " ".join(c)]
        mb_reads = [i for i, (c, _) in enumerate(calls) if "/repository/merge_base?" in " ".join(c)]
        self.assertEqual(len(source_reads), 2)
        self.assertEqual(len(mb_reads), 2)
        self.assertLess(source_reads[0], unpinned_idx)
        self.assertLess(mb_reads[0], unpinned_idx)
        self.assertGreater(source_reads[1], unpinned_idx)
        self.assertGreater(mb_reads[1], unpinned_idx)

    def test_409_diff_changed_refuses_unpinned_when_mr_or_live_refs_moved_before_retry(self):
        forge = GitLab()
        cases = [
            ("closed", {"mr_reads": [gitlab_mr(state="closed")]}, ApprovalStale),
            ("merged", {"mr_reads": [gitlab_mr(state="merged")]}, ApprovalStale),
            ("locked", {"mr_reads": [gitlab_mr(state="locked")]}, ApprovalRetry),
            ("head", {"mr_reads": [gitlab_mr(sha=NEW_HEAD)]}, ApprovalStale),
            ("base", {"mr_reads": [gitlab_mr(base_sha=NEW_BASE)]}, ApprovalStale),
            ("target", {"mr_reads": [gitlab_mr(target="release")]}, ApprovalStale),
            ("start", {"mr_reads": [gitlab_mr(start_sha=NEW_START)]}, ApprovalRetry),
            ("preparing", {"mr_reads": [gitlab_mr(detailed_merge_status="preparing")]}, ApprovalRetry),
            ("live_source_branch", {"mr_reads": [gitlab_mr()], "source_tips": [NEW_HEAD]}, ApprovalStale),
            ("live_merge_base", {"mr_reads": [gitlab_mr()], "merge_bases": [NEW_BASE]}, ApprovalStale),
        ]
        for label, runner_kwargs, expected_exc in cases:
            with self.subTest(case=label):
                events, on_unpinned = self._recorder()
                calls, fake_run = self._runner(approve_pinned=CommandError(DIFF_CHANGED_ERR), **runner_kwargs)
                with patch("auto_review.forge.gitlab.run", side_effect=fake_run), self.assertRaises(expected_exc):
                    forge.approve("team/service", gitlab_change(), on_unpinned=on_unpinned)
                self.assertEqual([p for _, p in self._posts(calls, "/approve")], [{"sha": HEAD}])
                self.assertEqual(events, [])

    def test_409_diff_changed_refuses_unpinned_when_diff_refs_incomplete(self):
        forge = GitLab()
        calls, fake_run = self._runner(mr_reads=[], approve_pinned=CommandError(DIFF_CHANGED_ERR))
        incomplete = gitlab_change(diff_refs={"base_sha": BASE, "head_sha": HEAD})
        with patch("auto_review.forge.gitlab.run", side_effect=fake_run):
            with self.assertRaises(ForgeError) as raised:
                forge.approve("team/service", incomplete)
        self.assertNotIsInstance(raised.exception, (ApprovalStale, ApprovalRetry))
        self.assertEqual(len(self._posts(calls, "/approve")), 1)

    def test_409_diff_changed_revokes_via_api_if_mr_or_live_refs_moved_during_unpinned_approve(self):
        forge = GitLab()
        cases = [
            ("head", {"mr_reads": [gitlab_mr(), gitlab_mr(), gitlab_mr(sha=NEW_HEAD)]}, ApprovalStale),
            ("base", {"mr_reads": [gitlab_mr(), gitlab_mr(), gitlab_mr(base_sha=NEW_BASE)]}, ApprovalStale),
            ("target", {"mr_reads": [gitlab_mr(), gitlab_mr(), gitlab_mr(target="release")]}, ApprovalStale),
            ("closed", {"mr_reads": [gitlab_mr(), gitlab_mr(), gitlab_mr(state="closed")]}, ApprovalStale),
            ("start", {"mr_reads": [gitlab_mr(), gitlab_mr(), gitlab_mr(start_sha=NEW_START)]}, ApprovalRetry),
            ("preparing", {"mr_reads": [gitlab_mr(), gitlab_mr(), gitlab_mr(detailed_merge_status="preparing")]}, ApprovalRetry),
            ("live_source_push_lag", {"mr_reads": [gitlab_mr(), gitlab_mr(), gitlab_mr()], "source_tips": [HEAD, NEW_HEAD]}, ApprovalStale),
            ("live_merge_base_lag", {"mr_reads": [gitlab_mr(), gitlab_mr(), gitlab_mr()], "merge_bases": [BASE, NEW_BASE]}, ApprovalStale),
            ("retarget_during_live_reads", {"mr_reads": [gitlab_mr(), gitlab_mr(), gitlab_mr(), gitlab_mr(target="release")]}, ApprovalStale),
        ]
        for label, runner_kwargs, expected_exc in cases:
            with self.subTest(case=label):
                events, on_unpinned = self._recorder()
                calls, fake_run = self._runner(approve_pinned=CommandError(DIFF_CHANGED_ERR), **runner_kwargs)
                with patch("auto_review.forge.gitlab.run", side_effect=fake_run), self.assertRaises(expected_exc):
                    forge.approve("team/service", gitlab_change(), on_unpinned=on_unpinned)
                self.assertEqual(len(self._posts(calls, "/merge_requests/7/unapprove")), 1)
                self.assertEqual([a for a, _ in events], ["pending", "revoke", "clear"])

    def test_unpinned_post_timeout_keeps_pending_while_definite_4xx_clears_it(self):
        forge = GitLab()
        timeout_events, on_timeout = self._recorder()
        _, fake_run = self._runner(
            mr_reads=[gitlab_mr(), gitlab_mr()],
            approve_pinned=CommandError(DIFF_CHANGED_ERR),
            approve_unpinned=CommandError("glab api --method POST … timed out after 60s"),
        )
        with patch("auto_review.forge.gitlab.run", side_effect=fake_run), self.assertRaises(ForgeError):
            forge.approve("team/service", gitlab_change(), on_unpinned=on_timeout)
        self.assertEqual([a for a, _ in timeout_events], ["pending"])

        reject_events, on_reject = self._recorder()
        _, fake_run = self._runner(
            mr_reads=[gitlab_mr(), gitlab_mr(), gitlab_mr()],
            approve_pinned=CommandError(DIFF_CHANGED_ERR),
            approve_unpinned=CommandError(UNAUTH_ERR),
        )
        with patch("auto_review.forge.gitlab.run", side_effect=fake_run), self.assertRaises(ForgeError):
            forge.approve("team/service", gitlab_change(), on_unpinned=on_reject)
        self.assertEqual([a for a, _ in reject_events], ["pending", "clear"])

    def test_unapprove_404_is_ok_when_push_already_reset_approval(self):
        forge = GitLab()
        calls, fake_run = self._runner(
            mr_reads=[gitlab_mr(), gitlab_mr(), gitlab_mr(sha=NEW_HEAD)],
            approvals=[{"approved_by": []}, {"approved_by": []}],
            approve_pinned=CommandError(DIFF_CHANGED_ERR),
            unapprove=CommandError("glab api --method POST … exited 1: glab: 404 Not found (HTTP 404)"),
        )
        with patch("auto_review.forge.gitlab.run", side_effect=fake_run), self.assertRaises(ApprovalStale):
            forge.approve("team/service", gitlab_change())
        self.assertEqual(len(self._posts(calls, "/unapprove")), 1)

    def test_unapprove_failure_marks_must_revoke_and_raises_revoke_failed(self):
        forge = GitLab()
        events, on_unpinned = self._recorder()
        calls, fake_run = self._runner(
            mr_reads=[gitlab_mr(), gitlab_mr(), gitlab_mr(sha=NEW_HEAD)],
            approvals=[{"approved_by": []}, {"approved_by": [{"user": {"username": "sgiath"}}]}],
            approve_pinned=CommandError(DIFF_CHANGED_ERR),
            unapprove=CommandError("glab api --method POST … exited 1: glab: Internal Server Error (HTTP 500)"),
        )
        with patch("auto_review.forge.gitlab.run", side_effect=fake_run), self.assertRaises(ApprovalRevokeFailed) as raised:
            forge.approve("team/service", gitlab_change(), on_unpinned=on_unpinned)
        self.assertFalse(raised.exception.permanent)
        self.assertEqual(len(self._posts(calls, "/unapprove")), 1)
        self.assertEqual([a for a, _ in events], ["pending", "revoke"])

    def test_after_read_failure_marks_revoke_and_revokes_unverified_approval(self):
        forge = GitLab()
        events, on_unpinned = self._recorder()
        calls, fake_run = self._runner(
            mr_reads=[gitlab_mr(), gitlab_mr(), CommandError("glab api … timed out after 60s")],
            approve_pinned=CommandError(DIFF_CHANGED_ERR),
        )
        with patch("auto_review.forge.gitlab.run", side_effect=fake_run):
            with self.assertRaises(ForgeError) as raised:
                forge.approve("team/service", gitlab_change(), on_unpinned=on_unpinned)
        self.assertNotIsInstance(raised.exception, (ApprovalStale, ApprovalRetry, ApprovalRevokeFailed))
        self.assertEqual(len(self._posts(calls, "/unapprove")), 1)
        self.assertEqual([a for a, _ in events], ["pending", "revoke", "clear"])

    def test_after_merged_cannot_verify_and_alerts_if_still_approved(self):
        forge = GitLab()
        with self.subTest("still_approved_alerts_permanently"):
            events, on_unpinned = self._recorder()
            calls, fake_run = self._runner(
                mr_reads=[gitlab_mr(), gitlab_mr(), gitlab_mr(state="merged")],
                approvals=[{"approved_by": []}, {"approved_by": [{"user": {"username": "sgiath"}}]}],
                source_tips=[HEAD], target_tips=[TARGET_TIP], merge_bases=[BASE],
                approve_pinned=CommandError(DIFF_CHANGED_ERR),
                unapprove=CommandError("glab api --method POST … exited 1: glab: 404 Not found (HTTP 404)"),
            )
            with patch("auto_review.forge.gitlab.run", side_effect=fake_run), self.assertRaises(ApprovalRevokeFailed) as raised:
                forge.approve("team/service", gitlab_change(), on_unpinned=on_unpinned)
            self.assertTrue(raised.exception.permanent)
            self.assertEqual([a for a, _ in events], ["pending", "revoke"])
            self.assertEqual(len(self._posts(calls, "/unapprove")), 1)
        with self.subTest("reconcile_after_merge_with_same_stored_refs_never_verifies"):
            pending = {
                "repo": "gitlab:team/service", "number": 7, "forge": "gitlab", "path": "team/service",
                "review_id": 1, "attempt": 1, "head_sha": HEAD, "base_sha": BASE, "start_sha": START,
                "target": "main", "url": "https://forge.invalid/7", "must_revoke": 0, "revoke_reason": None,
            }
            marked = []
            _, fake_run = self._runner(
                mr_reads=[gitlab_mr(state="merged")],
                approvals=[
                    {"approved_by": [{"user": {"username": "sgiath"}}]},
                    {"approved_by": [{"user": {"username": "sgiath"}}]},
                ],
                unapprove=CommandError("glab api --method POST … exited 1: glab: 404 Not found (HTTP 404)"),
            )
            with patch("auto_review.forge.gitlab.run", side_effect=fake_run), self.assertRaises(ApprovalRevokeFailed) as raised:
                forge.reconcile_unpinned_approval(pending, on_revoke=marked.append)
            self.assertTrue(raised.exception.permanent)
            self.assertEqual(len(marked), 1)
        with self.subTest("not_approved_after_merge_is_stale"):
            events, on_unpinned = self._recorder()
            _, fake_run = self._runner(
                mr_reads=[gitlab_mr(), gitlab_mr(), gitlab_mr(state="merged")],
                approvals=[{"approved_by": []}, {"approved_by": []}],
                source_tips=[HEAD], target_tips=[TARGET_TIP], merge_bases=[BASE],
                approve_pinned=CommandError(DIFF_CHANGED_ERR),
                unapprove=CommandError("glab api --method POST … exited 1: glab: 404 Not found (HTTP 404)"),
            )
            with patch("auto_review.forge.gitlab.run", side_effect=fake_run), self.assertRaises(ApprovalStale):
                forge.approve("team/service", gitlab_change(), on_unpinned=on_unpinned)
            self.assertEqual([a for a, _ in events], ["pending", "revoke", "clear"])

    def test_after_locked_keeps_pending_until_unlocked_or_merged(self):
        forge = GitLab()
        events, on_unpinned = self._recorder()
        calls, fake_run = self._runner(
            mr_reads=[gitlab_mr(), gitlab_mr(), gitlab_mr(state="locked")],
            source_tips=[HEAD],
            target_tips=[TARGET_TIP],
            merge_bases=[BASE],
            approve_pinned=CommandError(DIFF_CHANGED_ERR),
        )
        with patch("auto_review.forge.gitlab.run", side_effect=fake_run):
            with self.assertRaises(ForgeError) as raised:
                forge.approve("team/service", gitlab_change(), on_unpinned=on_unpinned)
        self.assertNotIsInstance(raised.exception, (ApprovalStale, ApprovalRevokeFailed))
        self.assertEqual([a for a, _ in events], ["pending"])
        self.assertEqual(self._posts(calls, "/unapprove"), [])

    def test_401_on_merged_mr_raises_stale_while_401_on_open_unchanged_raises_forge_error(self):
        forge = GitLab()
        with self.subTest("pinned_merged"):
            _, fake_run = self._runner(mr_reads=[gitlab_mr(state="merged")], approve_pinned=CommandError(UNAUTH_ERR))
            with patch("auto_review.forge.gitlab.run", side_effect=fake_run), self.assertRaises(ApprovalStale):
                forge.approve("team/service", gitlab_change())
        with self.subTest("pinned_locked"):
            _, fake_run = self._runner(mr_reads=[gitlab_mr(state="locked")], approve_pinned=CommandError(UNAUTH_ERR))
            with patch("auto_review.forge.gitlab.run", side_effect=fake_run), self.assertRaises(ApprovalRetry):
                forge.approve("team/service", gitlab_change())
        with self.subTest("pinned_open_unchanged"):
            _, fake_run = self._runner(mr_reads=[gitlab_mr()], approve_pinned=CommandError(UNAUTH_ERR))
            with patch("auto_review.forge.gitlab.run", side_effect=fake_run):
                with self.assertRaises(ForgeError) as raised:
                    forge.approve("team/service", gitlab_change())
            self.assertNotIsInstance(raised.exception, (ApprovalStale, ApprovalRetry))
        with self.subTest("unpinned_merged"):
            events, on_unpinned = self._recorder()
            _, fake_run = self._runner(
                mr_reads=[gitlab_mr(), gitlab_mr(), gitlab_mr(state="merged")],
                approve_pinned=CommandError(DIFF_CHANGED_ERR),
                approve_unpinned=CommandError(UNAUTH_ERR),
            )
            with patch("auto_review.forge.gitlab.run", side_effect=fake_run), self.assertRaises(ApprovalStale):
                forge.approve("team/service", gitlab_change(), on_unpinned=on_unpinned)
            self.assertEqual([a for a, _ in events], ["pending", "clear"])

    def test_409_head_mismatch_raises_stale_without_unpinned_retry(self):
        forge = GitLab()
        calls, fake_run = self._runner(mr_reads=[], approve_pinned=CommandError(HEAD_MISMATCH_ERR))
        with patch("auto_review.forge.gitlab.run", side_effect=fake_run), self.assertRaises(ApprovalStale):
            forge.approve("team/service", gitlab_change())
        self.assertEqual(len(self._posts(calls, "/approve")), 1)

    def test_mr_409_with_non_409_status_never_drops_sha(self):
        forge = GitLab()
        calls, fake_run = self._runner(
            number=409,
            mr_reads=[],
            approve_pinned=CommandError(
                "glab api --method POST projects/team%2Fservice/merge_requests/409/approve … exited 1: "
                "Merge request diff changed since a version with this SHA (HTTP 500)"
            ),
        )
        with patch("auto_review.forge.gitlab.run", side_effect=fake_run):
            with self.assertRaises(ForgeError) as raised:
                forge.approve("team/service", gitlab_change(number=409, url="https://forge.invalid/409"))
        self.assertNotIsInstance(raised.exception, (ApprovalStale, ApprovalRetry))
        self.assertEqual(len(self._posts(calls, "/approve")), 1)

    def test_reconcile_unpinned_approval_handles_all_recovery_states(self):
        forge = GitLab()
        pending = {
            "repo": "gitlab:team/service", "number": 7, "forge": "gitlab", "path": "team/service",
            "review_id": 1, "head_sha": HEAD, "base_sha": BASE, "start_sha": START,
            "target": "main", "url": "https://forge.invalid/7", "must_revoke": 0, "revoke_reason": None,
        }
        with self.subTest("absent"):
            _, fake_run = self._runner(mr_reads=[], approvals=[{"approved_by": []}])
            with patch("auto_review.forge.gitlab.run", side_effect=fake_run):
                self.assertEqual(forge.reconcile_unpinned_approval(pending), ("absent", ""))
        with self.subTest("verified"):
            _, fake_run = self._runner(
                mr_reads=[gitlab_mr(), gitlab_mr()],
                approvals=[{"approved_by": [{"user": {"username": "sgiath"}}]}],
                source_tips=[HEAD], target_tips=[TARGET_TIP], merge_bases=[BASE],
            )
            with patch("auto_review.forge.gitlab.run", side_effect=fake_run):
                self.assertEqual(forge.reconcile_unpinned_approval(pending), ("verified", ""))
        with self.subTest("merged_during_live_ref_reads_never_verifies"):
            marked = []
            _, fake_run = self._runner(
                mr_reads=[gitlab_mr(), gitlab_mr(state="merged", target="release")],
                approvals=[
                    {"approved_by": [{"user": {"username": "sgiath"}}]},
                    {"approved_by": [{"user": {"username": "sgiath"}}]},
                ],
                source_tips=[HEAD], target_tips=[TARGET_TIP], merge_bases=[BASE],
                unapprove=CommandError("glab api --method POST … exited 1: glab: 404 Not found (HTTP 404)"),
            )
            with patch("auto_review.forge.gitlab.run", side_effect=fake_run), self.assertRaises(ApprovalRevokeFailed) as raised:
                forge.reconcile_unpinned_approval(pending, on_revoke=marked.append)
            self.assertTrue(raised.exception.permanent)
            self.assertEqual(len(marked), 1)
        with self.subTest("locked_waits"):
            calls, fake_run = self._runner(
                mr_reads=[gitlab_mr(state="locked")],
                approvals=[{"approved_by": [{"user": {"username": "sgiath"}}]}],
            )
            with patch("auto_review.forge.gitlab.run", side_effect=fake_run):
                status, _ = forge.reconcile_unpinned_approval(pending)
            self.assertEqual(status, "pending")
            self.assertEqual(self._posts(calls, "/unapprove"), [])
        with self.subTest("revoked_on_live_source_push"):
            marked = []
            calls, fake_run = self._runner(
                mr_reads=[gitlab_mr()],
                approvals=[{"approved_by": [{"user": {"username": "sgiath"}}]}],
                source_tips=[NEW_HEAD], target_tips=[TARGET_TIP], merge_bases=[BASE],
            )
            with patch("auto_review.forge.gitlab.run", side_effect=fake_run):
                status, reason = forge.reconcile_unpinned_approval(pending, on_revoke=marked.append)
            self.assertEqual(status, "revoked")
            self.assertIn(NEW_HEAD[:8], reason)
            self.assertEqual(len(marked), 1)
            self.assertEqual(len(self._posts(calls, "/unapprove")), 1)
        with self.subTest("must_revoke_never_verifies_even_if_branch_reverts"):
            calls, fake_run = self._runner(
                mr_reads=[],
                approvals=[{"approved_by": [{"user": {"username": "sgiath"}}]}],
            )
            with patch("auto_review.forge.gitlab.run", side_effect=fake_run):
                status, reason = forge.reconcile_unpinned_approval(
                    {**pending, "must_revoke": 1, "revoke_reason": "source branch moved"}
                )
            self.assertEqual((status, reason), ("revoked", "source branch moved"))
            self.assertEqual(len(self._posts(calls, "/unapprove")), 1)
        with self.subTest("verification_error_on_known_approval_revokes"):
            marked = []
            calls, fake_run = self._runner(
                mr_reads=[gitlab_mr()],
                approvals=[{"approved_by": [{"user": {"username": "sgiath"}}]}],
                source_tips=[CommandError("glab api … exited 1: glab: Forbidden (HTTP 403)")],
            )
            with patch("auto_review.forge.gitlab.run", side_effect=fake_run):
                status, reason = forge.reconcile_unpinned_approval(pending, on_revoke=marked.append)
            self.assertEqual(status, "revoked")
            self.assertIn("could not verify", reason)
            self.assertEqual(len(marked), 1)
            self.assertEqual(len(self._posts(calls, "/unapprove")), 1)
        with self.subTest("permanent_revoke_failure_on_merged_moved_mr"):
            _, fake_run = self._runner(
                mr_reads=[gitlab_mr(state="merged", sha=NEW_HEAD)],
                approvals=[
                    {"approved_by": [{"user": {"username": "sgiath"}}]},
                    {"approved_by": [{"user": {"username": "sgiath"}}]},
                ],
                unapprove=CommandError("glab api --method POST … exited 1: glab: 404 Not found (HTTP 404)"),
            )
            with patch("auto_review.forge.gitlab.run", side_effect=fake_run):
                with self.assertRaises(ApprovalRevokeFailed) as raised:
                    forge.reconcile_unpinned_approval(pending)
            self.assertTrue(raised.exception.permanent)


class GitHubApprovalTest(unittest.TestCase):
    def _runner(self, *, number=7, pr_state="OPEN", head_sha=HEAD, base_sha=BASE, target="main", post_error=None):
        def fake_run(cmd, **kwargs):
            if cmd[:2] == ["gh", "api"]:
                if "--method" in cmd:
                    if post_error:
                        raise post_error
                    return json.dumps({"id": 1})
                endpoint = cmd[-1]
                if endpoint == "user":
                    return json.dumps({"login": "sgiath"})
                if "/reviews" in endpoint:
                    return json.dumps([])
                if "/compare/" in endpoint:
                    return json.dumps({"merge_base_commit": {"sha": base_sha}})
                raise AssertionError(f"unexpected gh api call: {cmd}")
            if cmd[:3] == ["gh", "pr", "view"]:
                return json.dumps({
                    "number": number,
                    "title": "Fix calculation",
                    "body": "",
                    "url": f"https://forge.invalid/{number}",
                    "state": pr_state,
                    "isDraft": False,
                    "author": {"login": "alice"},
                    "labels": [],
                    "headRefOid": head_sha,
                    "baseRefName": target,
                    "baseRefOid": "0" * 40,
                    "reviewRequests": [{"login": "sgiath"}],
                    "statusCheckRollup": [],
                })
            raise AssertionError(f"unexpected command: {cmd}")

        return fake_run

    def test_422_on_moved_pr_raises_stale(self):
        forge = GitHub()
        item = change(repo="github:owner/repo", state="open", diff_refs={})
        err = CommandError("gh api … exited 1: gh: Commit is not part of the pull request (HTTP 422)")
        with patch("auto_review.forge.github.run", side_effect=self._runner(head_sha=NEW_HEAD, post_error=err)):
            with self.assertRaises(ApprovalStale):
                forge.approve("owner/repo", item)

    def test_422_on_unmoved_pr_reraises_forge_error(self):
        forge = GitHub()
        item = change(repo="github:owner/repo", state="open", diff_refs={})
        err = CommandError("gh api … exited 1: gh: Can not approve your own pull request (HTTP 422)")
        with patch("auto_review.forge.github.run", side_effect=self._runner(post_error=err)):
            with self.assertRaises(ForgeError) as raised:
                forge.approve("owner/repo", item)
        self.assertNotIsInstance(raised.exception, ApprovalStale)

    def test_pr_422_with_http_403_never_treated_as_stale(self):
        forge = GitHub()
        item = change(repo="github:owner/repo", number=422, state="open", diff_refs={})
        err = CommandError("gh api … exited 1: gh: Resource not accessible by integration (HTTP 403)")
        with patch("auto_review.forge.github.run", side_effect=self._runner(number=422, head_sha=NEW_HEAD, post_error=err)):
            with self.assertRaises(ForgeError) as raised:
                forge.approve("owner/repo", item)
        self.assertNotIsInstance(raised.exception, ApprovalStale)
