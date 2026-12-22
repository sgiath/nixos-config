from copy import deepcopy
from datetime import datetime, timezone
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

from auto_review.forge.base import ForgeError
from auto_review.forge.github import GitHub
from auto_review.models import ThreadState
from tests.engine_case import EngineCase
from tests.fakes import Forge, REPO, change, raw_finding


class SchedulingTest(EngineCase):
    def test_many_github_watches_share_one_current_request_list_and_recheck_each_pr(self):
        requested = self.other_repo()
        for i in range(117):
            path = f"owner/repo-{i}"
            self.config["repos"]["github:" + path] = dict(self.config["repos"][requested.repo], path=path)
        forge = self.engine.forges["github"] = GitHub()
        forge.whoami = lambda: "sgiath"
        forge._get_all = Mock(return_value=[])
        hit = dict(repository_url="https://api.github.com/repos/Owner/Other", number=9,
                   title="Requested review", html_url=requested.url)
        forge._get = Mock(side_effect=[
            dict(total_count=1, incomplete_results=False, items=[hit]),
            dict(total_count=0, incomplete_results=False, items=[]),
        ])
        forge.change = Mock(return_value=change(repo=requested.repo, number=9, review_requested=False))
        self.engine.tick()
        self.assertEqual(forge._get_all.call_count, 0, "an empty watch must not cost a pulls request")
        self.assertEqual(forge._get.call_count, 1)
        self.assertEqual([r["reason"] for r in self.engine.waiting()], ["review not requested"])
        self.assertEqual(self.t3.launches, [])
        self.engine.tick()
        self.assertEqual(self.engine.waiting(), [])
        self.assertEqual(forge._get.call_count, 2)
        forge.change.assert_called_once_with("owner/other", 9, "sgiath")

    def test_search_reads_direct_requests_only_in_creation_order_and_rejects_moving_pages(self):
        github = GitHub()
        def hit(n):
            return dict(repository_url="https://api.github.com/repos/owner/repo", number=n,
                        title=f"PR {n}", html_url=f"https://github.com/owner/repo/pull/{n}")
        first = dict(total_count=101, incomplete_results=False, items=[hit(i) for i in range(1, 101)])
        second = dict(first, items=[hit(101)])
        github._get = Mock(side_effect=[first, second, first, dict(second, items=[hit(100)])])
        self.assertEqual([r["number"] for r in github.discovered("sgiath")], list(range(1, 102)))
        with self.subTest("direct requests"):
            query = parse_qs(urlsplit(github._get.call_args.args[0]).query)
            self.assertIn("user-review-requested:@me", query["q"][0].split())
            self.assertEqual((query.get("sort"), query.get("order")), (["created"], ["asc"]))
        with self.subTest("overlapping pages"), self.assertRaises(ForgeError):
            github.discovered("sgiath")

    def test_failed_identity_or_search_does_not_repeat_the_failure_per_watch_or_block_gitlab(self):
        repo = self.other_repo()
        for i in range(25):
            path = f"owner/repo-{i}"
            self.config["repos"]["github:" + path] = dict(self.config["repos"][repo.repo], path=path)
        self.github.whoami = Mock(side_effect=ForgeError("offline"))
        self.github.candidates = Mock(return_value=[])
        self.forge.add(change())
        self.engine.tick()
        with self.subTest("identity unavailable"):
            self.assertEqual(self.github.whoami.call_count, 1)
        self.github.whoami = lambda: "sgiath"
        self.github.discovered = Mock(side_effect=ForgeError("search unavailable"))
        self.engine.tick()
        self.assertIn("search unavailable", self.engine.last_poll_error or "")
        self.github.candidates.assert_not_called()
        self.assertEqual(len(self.t3.launches), 1)

    def test_incomplete_search_rotates_a_bounded_batch_of_watches(self):
        item = self.other_repo()
        for i in range(24):
            path = f"owner/repo-{i}"
            self.config["repos"]["github:" + path] = dict(self.config["repos"][item.repo], path=path)
        github = self.engine.forges["github"] = GitHub()
        github.whoami = lambda: "sgiath"
        github._get = Mock(return_value=dict(total_count=1001, incomplete_results=False, items=[]))
        github.candidates = Mock(return_value=[])
        for _ in range(3):
            previous = github.candidates.call_count
            self.engine.tick()
            self.assertLessEqual(github.candidates.call_count - previous, 10)
            self.assertIsNotNone(self.engine.last_poll_error)
        paths = {r["path"] for r in self.config["repos"].values() if r["forge"] == "github"}
        self.assertEqual({call.args[0] for call in github.candidates.call_args_list}, paths)

    def test_malformed_search_ends_only_github_discovery_and_the_next_poll_recovers(self):
        self.other_repo()
        github = self.engine.forges["github"] = GitHub()
        github.whoami = lambda: "sgiath"
        github._get = Mock(side_effect=[
            dict(total_count=1, incomplete_results=False, items=[dict(repository_url=None)]),
            dict(total_count=0, incomplete_results=False, items=[]),
        ])
        github._get_all = Mock(return_value=[])
        self.forge.add(change())
        try:
            self.engine.tick()
        except Exception as error:
            self.fail(f"Malformed GitHub response interrupted the poll: {error}")
        self.assertIsNotNone(self.engine.last_poll_error)
        self.assertEqual(len(self.t3.launches), 1)
        self.engine.tick()
        self.assertIsNone(self.engine.last_poll_error)
        github._get_all.assert_not_called()

    def test_disabled_watches_only_check_for_unwatched_requests_on_the_discovery_interval(self):
        item = self.other_repo()
        self.config["repos"][item.repo]["enabled"] = False
        self.github.discovered = Mock(return_value=[])
        self.forge.discovered = Mock(return_value=[])
        for minutes in (0, 1, 10):
            self.clock.advance(minutes=minutes)
            self.engine.tick()
        self.assertEqual(self.github.discovered.call_count, 2)
        self.assertEqual(self.forge.discovered.call_count, 2)

    def test_incomplete_github_search_preserves_direct_lookup_and_author_watches(self):
        requested = self.other_repo()
        self.config["repos"][requested.repo]["rules"]["include_authors"] = ["alice"]
        second = dict(self.config["repos"][requested.repo], path="owner/second",
                      rules=self.config["repos"][REPO]["rules"])
        self.config["repos"]["github:owner/second"] = second
        forge = self.engine.forges["github"] = GitHub()
        forge.whoami = lambda: "sgiath"
        forge._get = Mock(side_effect=[
            dict(total_count=1, incomplete_results=True, items=[]),
            dict(total_count=0, incomplete_results=False, items=[]),
        ])
        by_author = [dict(number=9, user={"login": "alice"}, requested_reviewers=[])]
        requested_pr = [dict(number=9, user={"login": "bob"}, requested_reviewers=[{"login": "sgiath"}])]
        forge._get_all = Mock(side_effect=[by_author, requested_pr, by_author, []])
        forge.change = lambda path, number, me: change(repo="github:" + path, number=number, draft=True,
                                                        review_requested=path == "owner/second")
        self.engine.tick()
        self.assertEqual(len(self.engine.waiting()), 2)
        self.engine.tick()
        self.assertEqual([r["repo"] for r in self.engine.waiting()], [requested.repo])
        self.assertEqual(forge._get_all.call_count, 3)

    def test_max_concurrent_leaves_excess_work_queued(self):
        self.config["max_concurrent"] = 2
        for number in (1, 2, 3):
            self.forge.add(change(number=number))
        self.engine.tick()
        self.assertEqual(len(self.t3.launches), 2)
        self.assertEqual(len(self.store.in_status("running")), 2)
        self.assertEqual(len(self.store.in_status("queued")), 1)
        first = self.store.in_status("running")[0]
        self.finish(first["id"])
        self.engine.tick()
        self.assertEqual(len(self.t3.launches), 3)
        self.assertEqual(len(self.store.in_status("running")), 2)

    def test_daily_cap_resets_at_local_midnight_not_utc_midnight(self):
        self.config["max_launches_per_day"] = 1
        self.config["timezone"] = "Europe/Prague"
        # November: Prague is UTC+1. Both launches are on November 5 in UTC.
        self.clock.value = datetime(2026, 11, 5, 22, 59, tzinfo=timezone.utc)
        self.start(change(number=1))
        self.forge.add(change(number=2))
        self.engine.tick()
        self.assertEqual(len(self.t3.launches), 1)
        self.assertEqual(len(self.store.in_status("queued")), 1)
        self.clock.advance(minutes=2)
        self.engine.tick()
        self.assertEqual(len(self.t3.launches), 2)

    def test_retry_does_not_erase_an_attempt_from_daily_launch_budget(self):
        self.config["max_launches_per_day"] = 1
        review_id = self.start()
        self.finish(review_id)
        self.engine.retry(review_id)
        self.engine.tick()
        self.assertEqual(self.row(review_id)["status"], "queued")
        self.assertEqual(len(self.t3.launches), 1)
        self.clock.advance(days=1)
        self.engine.tick()
        self.assertEqual(self.row(review_id)["status"], "running")
        self.assertEqual(len(self.t3.launches), 2)

    def test_quiet_window_across_midnight_blocks_launch_until_end(self):
        self.config["quiet_hours"] = {"enabled": True, "start": "22:00", "end": "07:00"}
        self.config["timezone"] = "Europe/Prague"
        self.forge.add(change())
        for utc in ((2026, 11, 5, 21, 0), (2026, 11, 6, 0, 0), (2026, 11, 6, 5, 59)):
            with self.subTest(utc=utc):
                self.clock.value = datetime(*utc, tzinfo=timezone.utc)
                self.engine.tick()
                self.assertEqual(self.t3.launches, [])
        self.clock.value = datetime(2026, 11, 6, 6, 0, tzinfo=timezone.utc)
        self.engine.tick()
        self.assertEqual(len(self.t3.launches), 1)

    def test_quiet_window_holds_completed_findings_until_posting_allowed(self):
        self.config["quiet_hours"] = {"enabled": True, "start": "22:00", "end": "07:00"}
        self.config["review_timeout_minutes"] = 1440
        self.clock.value = datetime(2026, 11, 5, 20, 59, tzinfo=timezone.utc)
        review_id = self.start()
        self.complete(review_id, findings=[raw_finding()])
        self.clock.advance(minutes=1)
        self.engine.tick()
        self.assertIn(self.row(review_id)["thread_id"], self.t3.reads)
        self.assertEqual(self.forge.posts, [])
        self.clock.value = datetime(2026, 11, 6, 5, 59, tzinfo=timezone.utc)
        self.engine.tick()
        self.assertEqual(self.forge.posts, [])
        self.clock.advance(minutes=1)
        self.until(lambda: self.row(review_id)["status"] == "done", "quiet end should release posting")
        self.assertEqual(self.states(review_id), {"SR-1": "posted"})

    def test_pause_blocks_launches(self):
        self.config["paused"] = True
        self.forge.add(change())
        self.engine.tick()
        self.assertEqual(self.t3.launches, [])

    def test_pause_still_reads_running_threads(self):
        review_id = self.start()
        self.config["paused"] = True
        before = len(self.t3.reads)
        self.engine.tick()
        self.assertEqual(self.t3.reads[before:], [self.row(review_id)["thread_id"]])
        self.assertEqual(self.row(review_id)["status"], "running")

    def test_pause_holds_posts_and_resume_posts_once(self):
        review_id = self.start()
        self.complete(review_id, findings=[raw_finding()])
        self.config["paused"] = True
        for _ in range(3):
            self.engine.tick()
        self.assertEqual(self.forge.posts, [])
        self.assertEqual(self.forge.approvals, [])
        self.config["paused"] = False
        self.until(lambda: self.row(review_id)["status"] == "done", "unpause should release posts")
        self.assertEqual([c.finding_id for c in self.forge.posts], ["SR-1"])

    def test_pause_applied_during_pre_post_read_overrides_tick_snapshot(self):
        review_id = self.start()

        class PausingForge(Forge):
            def change(self, path, number, me):
                self.config["paused"] = True
                return super().change(path, number, me)

        pausing = PausingForge(self.journal)
        pausing.config = self.config
        pausing.add(change())
        self.forge = self.engine.forges["gitlab"] = pausing
        self.engine.settings = lambda: deepcopy(self.config)
        self.complete(review_id, findings=[raw_finding()])
        self.engine.tick()
        self.assertTrue(self.config["paused"])
        self.assertEqual(self.forge.post_attempts, [])
        self.assertEqual(self.forge.approvals, [])
        self.assertFalse(self.row(review_id)["approved"])
        self.forge.change = lambda path, number, me: Forge.change(self.forge, path, number, me)
        self.config["paused"] = False
        self.until(lambda: self.row(review_id)["status"] == "done", "unpause should release held findings")
        self.engine.tick()
        self.assertEqual([c.finding_id for c in self.forge.posts], ["SR-1"])
        self.assertEqual(len(self.forge.post_attempts), 1)

    def test_disabled_repo_is_not_launched(self):
        self.config["repos"][REPO]["enabled"] = False
        self.forge.add(change())
        self.engine.tick()
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.t3.launches, [])

    def test_draft_waits_without_claim_and_is_reconsidered(self):
        self.forge.add(change(draft=True))
        self.engine.tick()
        self.assertEqual(self.rows(), [])
        [waiting] = self.engine.waiting()
        self.assertEqual((waiting["repo"], waiting["number"]), (REPO, 7))
        self.assertIn("draft", waiting["reason"].lower())
        self.forge.add(change())
        self.engine.tick()
        self.assertEqual(len(self.t3.launches), 1)
        self.assertEqual(self.engine.waiting(), [])

    def test_queued_change_is_rechecked_before_launch(self):
        for field, value in (("state", "closed"), ("head_sha", "c" * 40),
                             ("base_sha", "d" * 40), ("author", "sgiath")):
            with self.subTest(field=field):
                item = change(number=100 + len(self.store.in_status("cancelled")))
                self.forge.add(item)
                review_id = self.claim(item)
                # Suppress discovery only: advancement/queued launch must re-read evidence itself.
                self.forge.candidates = lambda path, me, include_authors: []
                from dataclasses import replace
                self.forge.add(replace(item, **{field: value}))
                self.engine.tick()
                self.assertEqual(self.row(review_id)["status"], "cancelled")
                self.assertEqual(self.t3.launches, [])


class UsageLimitTest(EngineCase):
    def test_late_observation_counts_active_time_only_until_thread_limit_timestamp(self):
        self.config["review_timeout_minutes"] = 20
        review_id = self.start()
        thread_id = self.row(review_id)["thread_id"]
        self.clock.advance(minutes=10)
        limited_at = self.clock.iso()
        self.t3.states[thread_id] = ThreadState(
            "limited", updated_at=limited_at, limit_reset="2026-11-08T12:10:00Z")
        self.clock.advance(days=3)
        self.engine.tick()
        self.assertAlmostEqual(self.row(review_id)["active_seconds"], 10 * 60, delta=1)
        self.until(lambda: self.row(review_id)["status"] == "running", "reset should continue the review")
        self.engine.tick()
        row = self.row(review_id)
        self.assertEqual(row["status"], "running")
        self.assertEqual(row["thread_id"], thread_id)
        self.assertEqual([t for t, _ in self.t3.sends], [thread_id])
        self.assertEqual(len(self.t3.launches), 1)
        self.assertEqual(self.t3.stops, [])

    def limited(self):
        review_id = self.start()
        thread_id = self.row(review_id)["thread_id"]
        self.t3.states[thread_id] = ThreadState(
            "limited", limit_reset="2026-11-08T12:00:00Z", error="weekly usage limit")
        self.engine.tick()
        self.assertEqual(self.row(review_id)["status"], "limited")
        self.assertEqual(self.row(review_id)["limited_until"], "2026-11-08T12:00:00Z")
        self.assertFalse(self.row(review_id)["settled"])
        self.assertEqual(self.t3.settles, [])
        return review_id, thread_id

    def test_three_day_limit_blocks_only_its_provider(self):
        review_id, _ = self.limited()
        self.assertEqual(self.store.limits(self.clock.iso())["provider-a"]["until"], "2026-11-08T12:00:00Z")
        self.forge.add(change(number=8))
        other = self.other_repo()
        self.github.add(other)
        self.engine.tick()
        self.assertEqual(self.row(review_id)["status"], "limited")
        self.assertEqual([c["selection"].provider for c in self.t3.launches], ["provider-a", "provider-b"])
        self.assertEqual(self.store.for_mr(REPO, 8)[0]["status"], "queued")

    def test_before_reset_no_continue_and_no_new_provider_launch(self):
        review_id, _ = self.limited()
        self.forge.add(change(number=8))
        self.clock.advance(days=2, hours=23, minutes=59)
        self.engine.tick()
        self.assertEqual(self.row(review_id)["status"], "limited")
        self.assertEqual(self.t3.sends, [])
        self.assertEqual(len(self.t3.launches), 1)

    def test_at_reset_continues_same_thread_without_new_launch(self):
        review_id, thread_id = self.limited()
        self.clock.advance(days=3)
        self.engine.tick()
        self.assertEqual(self.row(review_id)["status"], "running")
        self.assertEqual(self.row(review_id)["thread_id"], thread_id)
        self.assertEqual(len(self.t3.launches), 1)
        self.assertEqual(len(self.t3.sends), 1)
        self.assertEqual(self.t3.sends[0][0], thread_id)
        self.assertIn("continue", self.t3.sends[0][1].lower())
        self.assertEqual(self.store.limits(self.clock.iso()), {})
        self.engine.tick()
        self.assertEqual(len(self.t3.sends), 1)

    def test_after_reset_also_continues_existing_thread(self):
        review_id, thread_id = self.limited()
        self.clock.advance(days=3, minutes=1)
        self.engine.tick()
        self.assertEqual(self.row(review_id)["status"], "running")
        self.assertEqual([t for t, _ in self.t3.sends], [thread_id])
        self.assertEqual(len(self.t3.launches), 1)

    def test_limited_days_do_not_count_toward_active_timeout(self):
        self.config["review_timeout_minutes"] = 20
        review_id = self.start()
        thread_id = self.row(review_id)["thread_id"]
        self.clock.advance(minutes=10)
        self.t3.states[thread_id] = ThreadState("limited", limit_reset="2026-11-08T12:10:00Z")
        self.engine.tick()
        self.clock.advance(days=3)
        self.engine.tick()
        self.assertEqual(self.row(review_id)["status"], "running")
        self.clock.advance(minutes=5)
        self.engine.tick()
        row = self.row(review_id)
        self.assertEqual(row["status"], "running")
        self.assertLessEqual(row["active_seconds"], 15 * 60)
        self.clock.advance(minutes=16)
        self.engine.tick()
        self.assertEqual(self.row(review_id)["status"], "failed")
        self.assertEqual(self.t3.settles, [])

    def test_limit_without_a_reset_time_says_the_wait_is_a_guess(self):
        review_id = self.start()
        thread_id = self.row(review_id)["thread_id"]
        self.t3.states[thread_id] = ThreadState("limited", error="usage limit reached")
        self.engine.tick()
        self.assertEqual(self.row(review_id)["limited_until"], "2026-11-05T12:30:00Z")
        [event] = [e for e in self.store.events(review_id=review_id) if "usage limit" in e["message"]]
        self.assertEqual(event["level"], "warn")
        self.assertIn("no reset time", event["message"])

    def test_limited_review_occupies_a_concurrency_slot(self):
        self.config["max_concurrent"] = 1
        self.limited()
        other = self.other_repo()
        self.github.add(other)
        self.engine.tick()
        self.assertEqual(len(self.t3.launches), 1)
        self.assertEqual(self.store.for_mr(other.repo, other.number)[0]["status"], "queued")
