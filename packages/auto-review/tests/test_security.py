import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

from auto_review.server import App, _handler
from auto_review.t3 import T3Client, T3Error


class SecurityTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.settings = Mock()
        self.settings.get.return_value = {"paused": False, "dry_run": False}
        self.t3 = Mock()
        self.head = "a" * 40
        self.row = {"number": 123, "head": self.head, "hold": 8}
        self.key = f"/api/security/ce/123/{self.head}"
        self.engine = Mock()
        self.engine.runs = self.home / "runs"
        self.engine.quiet.return_value = (False, None)
        self.setup_app()

    def setup_app(self):
        self.app = App(self.engine, Mock(), self.settings, self.t3, 0)
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), lambda *args: handler(*args))
        self.app.port = self.http.server_port
        handler = _handler(self.app)
        threading.Thread(target=self.http.serve_forever, kwargs={"poll_interval": 0.01}).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        self.origin = f"http://127.0.0.1:{self.app.port}"

    def request(self, action=None, origin=None):
        con = http.client.HTTPConnection("127.0.0.1", self.app.port, timeout=5)
        try:
            headers = {"Content-Type": "application/json", "Origin": origin or self.origin}
            con.request("POST" if action else "GET", self.key if action else "/api/security",
                        json.dumps(action) if action else None, headers)
            r = con.getresponse()
            return r.status, json.loads(r.read())
        finally:
            con.close()

    def test_security_is_a_view_of_auto_review(self):
        status, items = self.request()
        self.assertEqual(status, 200)
        self.assertEqual(items, [])
        self.t3.launch.assert_not_called()

    def enable(self):
        self.engine.settings.return_value = {"paused": False, "dry_run": False, "auto_settle": True,
                                             "repos": {"github:CrazyEggInc/ce": {"enabled": True}}}
        self.engine.t3 = self.t3
        self.t3.launch.return_value = {"url": "https://app.t3.codes/threads/test/example"}
        self.backend = self.enterContext(patch("auto_review.security.Security.call"))
        self.holds = [dict(self.row, repo="ce")]

        def call(action, **args):
            if action == "list":
                return self.holds
            if action == "prepare":
                self.folder = self.app.worker.security.results / args["ticket"]
                self.folder.mkdir(parents=True)
                (self.folder / "request").write_text(json.dumps([123, self.head, "b" * 40]))
                return dict(base="b" * 40, project="demo", message="review")
            if action == "confirm":
                return {"submitted": True}
            self.fail(action)

        self.backend.side_effect = call

    def test_github_only_rows_cannot_inherit_a_local_review_or_its_grant(self):
        self.enable()
        self.start()
        (self.folder / "result").write_text(json.dumps(dict(decision="clean", summary="Local verdict")))
        self.holds.append(dict(self.row, repo="other"))
        local, other = self.request()[1]
        self.assertEqual(local["status"], "clean")
        self.assertIsNone(other["token"])
        self.assertFalse(other.get("summary"))
        self.assertFalse(other.get("thread"))
        self.holds[:] = [dict(self.row, repo="ce", hold=None), dict(self.row, repo="other", hold=None)]
        status, rows = self.request()
        self.assertEqual(status, 200)
        self.assertEqual([r["token"] for r in rows], [None, None])
        self.assertEqual(self.request({"action": "approve", "token": local["token"]})[0], 409)
        self.assertFalse(any(c.args[0] == "confirm" for c in self.backend.call_args_list))

    def test_external_hold_launches_only_a_read_only_thread_from_the_configured_project(self):
        self.enable()
        self.engine.settings.return_value["repos"]["github:CrazyEggInc/vpc"] = dict(enabled=True, t3_project="home")
        self.holds.append(dict(self.row, repo="vpc", hold=None, reason="binary"))
        client = self.engine.t3 = T3Client()
        link = "t3-thread://v2/env/thread"
        responses = {"t3_thread_list": {"threads": []}, "orchestrator_capabilities": {"providers": []},
                     "t3_thread_launch": {"threadId": "thread", "link": link}}
        call = self.enterContext(patch.object(client, "_call", side_effect=lambda tool, args: responses[tool]))
        local, external = self.request()[1]
        self.assertTrue(external.get("investigation_token"))
        self.assertIsNone(external["token"])
        call.assert_not_called()
        action = dict(action="investigate", token=external["investigation_token"])
        self.assertEqual(self.request(action)[0], 409)
        self.key = f"/api/security/vpc/123/{self.head}"
        self.assertEqual(self.request(dict(action="start", token=local["token"]))[0], 409)
        self.assertEqual(self.request(dict(action="approve", token=action["token"]))[0], 409)
        self.assertEqual(self.request(action, origin="https://elsewhere.invalid")[0], 403)
        self.assertEqual(self.request(action)[0], 202)
        self.assertEqual(self.request(action)[0], 409)
        self.app.worker._actions()
        [launch] = [c.args[1] for c in call.call_args_list if c.args[0] == "t3_thread_launch"]
        self.assertEqual((launch["runtimeMode"], launch["interactionMode"]), ("approval-required", "plan"))
        self.assertEqual((launch["projectId"], launch["workspaceStrategy"]), ("home", {"type": "root"}))
        self.assertEqual(launch["modelSelection"]["model"], "claude-mythos-5-2")
        self.assertIn("CrazyEggInc/vpc", launch["message"])
        self.assertIn(self.head, launch["message"])
        self.setup_app()
        unchanged, result = self.request()[1]
        self.assertEqual(result["thread"], link)
        self.assertIsNone(result.get("investigation_token"))
        self.assertIsNone(result["token"])
        self.assertEqual(unchanged["status"], "ready")
        self.assertTrue(all(c.args[0] == "list" for c in self.backend.call_args_list))

    def investigation(self, *, adopt=False):
        self.enable()
        self.watch = dict(enabled=True, t3_project="home")
        self.engine.settings.return_value["repos"]["github:CrazyEggInc/vpc"] = self.watch
        self.key = f"/api/security/vpc/123/{self.head}"
        self.manual = dict(self.row, repo="vpc", hold=None, reason="binary", alert=7, sent=1700000000,
                           base="b" * 40, auto_merge=False, manual=True)
        self.holds[:] = [self.manual]
        self.submissions = []

        def adapter(action, **args):
            if action == "list":
                return self.holds
            self.assertEqual(action, "confirm_manual")
            self.submissions.append(args)
            return {"submitted": True}

        self.backend.side_effect = adapter
        self.engine.t3 = T3Client()
        self.thread = dict(threadId="mcp:trial", projectId="home", latestRunId="first", status="completed",
                           model="claude-mythos-5-2", providerInstanceId="claudeAgent", pendingRequestCount=0,
                           activeRunId=None, interactionMode="plan", runtimeMode="approval-required", runCount=1)
        self.run = dict(status="completed", runId="first", ordinal=1, providerInstanceId="claudeAgent",
                        model="claude-mythos-5-2", executedModel="claude-mythos-5-2")
        self.report = dict(type="assistant_message", status="completed", runId="first", sourceThreadId="mcp:trial",
                           text="One concern for the independent writer.", createdBy="agent", visibility="local")
        responses = {"t3_thread_list": {"threads": []}, "orchestrator_capabilities": {"providers": []},
                     "t3_thread_launch": dict(threadId="mcp:trial", runId="first",
                                             link="https://app.t3.codes/threads/env/mcp%3Atrial"),
                     "t3_thread_read": dict(thread=self.thread, recentRuns=[self.run], items=[self.report]),
                     "t3_thread_organize": {"settled": True}}
        self.history = responses["t3_thread_read"]

        def t3(tool, args, **kwargs):
            if adopt and tool == "t3_thread_list":
                self.thread.update(latestRunId="next", runCount=2)
                self.history["recentRuns"].append(dict(self.run, runId="next", ordinal=2))
                self.history["items"].append(dict(self.report, runId="next"))
                return {"threads": [dict(self.thread, title="Investigate " + args["titleContains"],
                                         link=responses["t3_thread_launch"]["link"])]}
            return responses[tool]

        self.enterContext(patch.object(self.engine.t3, "_call", side_effect=t3))
        [item] = self.request()[1]
        self.assertEqual(self.request(dict(action="investigate", token=item["investigation_token"]))[0], 202)
        self.app.worker._actions()
        self.setup_app()

    def poll_once(self):
        worker = self.app.worker
        self.settings.get.return_value["poll_interval_seconds"] = 0
        self.engine.tick.side_effect = worker.stopping.set
        worker.run()

    def settlements(self):
        return [c.args[1] for c in self.engine.t3._call.call_args_list if c.args[0] == "t3_thread_organize"]

    def test_manual_approval_settles_only_its_investigation_after_the_verified_receipt(self):
        self.investigation(adopt=True)
        [item] = self.request()[1]
        action = dict(action="approve_manual", token=item["token"])
        self.assertEqual(self.request(action)[0], 202)
        self.assertEqual(self.settlements(), [])
        self.poll_once()
        self.assertEqual(self.request()[1][0]["investigation"], "submitted")
        self.assertEqual(self.submissions[0]["head"], self.head)
        self.setup_app()
        self.poll_once()
        self.assertEqual(len(self.submissions), 1)
        self.assertEqual(self.settlements(), [{"threadId": "mcp:trial", "action": "settle"}])

    def confirm_ce(self, history):
        self.enable()
        self.t3.launch.return_value.update(thread_id="example", run_id="review")
        self.start()
        (self.folder / "result").write_text(json.dumps(dict(decision="clean", summary="Clean")))
        self.setup_app()
        self.engine.t3 = T3Client()
        self.enterContext(patch.object(self.engine.t3, "_call", return_value=history))
        [item] = self.request()[1]
        with patch("time.time", return_value=1797955200):
            self.assertEqual(self.request(dict(action="approve", token=item["token"]))[0], 202)
        self.poll_once()
        self.assertEqual(self.request()[1][0]["status"], "submitted")

    def test_clean_ce_approval_settles_the_original_thread_after_restart(self):
        thread = dict(threadId="example", projectId="demo", latestRunId="review",
                      pendingRequestCount=0, status="running", activeRunId="review")
        items = [dict(type="user_message", runId="review", updatedAt="2026-12-22T15:59:00Z")]
        self.confirm_ce(dict(thread=thread, items=items))
        self.assertEqual(self.settlements(), [])
        thread.update(status="completed", activeRunId=None)
        self.setup_app()
        self.poll_once()
        self.assertEqual(self.settlements(), [{"threadId": "example", "action": "settle"}])

    def test_ce_background_completion_is_part_of_the_review(self):
        thread = dict(threadId="example", projectId="demo", latestRunId="resume",
                      pendingRequestCount=0, status="completed")
        items = [dict(type="user_message", runId="review", updatedAt="2026-12-22T15:59:00Z"),
                 dict(type="assistant_message", runId="review"),
                 dict(type="assistant_message", runId="resume")]
        self.confirm_ce(dict(thread=thread, items=items))
        self.assertEqual(self.settlements(), [{"threadId": "example", "action": "settle"}])

    def check_newer_ce_message(self, run_id):
        thread = dict(threadId="example", projectId="demo", latestRunId=run_id,
                      pendingRequestCount=0, status="completed")
        items = [dict(type="user_message", runId="review", updatedAt="2026-12-22T15:59:00Z"),
                 dict(type="user_message", runId=run_id, updatedAt="2026-12-22T16:00:01Z")]
        self.confirm_ce(dict(thread=thread, items=items))
        self.assertEqual(self.settlements(), [])

    def test_ce_follow_up_queued_after_the_click_is_left_open(self):
        self.check_newer_ce_message("next")

    def test_ce_follow_up_in_the_same_run_after_the_click_is_left_open(self):
        self.check_newer_ce_message("review")

    def test_retry_after_a_t3_outage_never_repeats_the_approval(self):
        self.investigation()
        [item] = self.request()[1]
        self.assertEqual(self.request(dict(action="approve_manual", token=item["token"]))[0], 202)
        call = self.engine.t3._call.side_effect

        def offline(tool, args, **kwargs):
            if tool == "t3_thread_organize":
                raise T3Error("unavailable")
            return call(tool, args, **kwargs)

        self.engine.t3._call.side_effect = offline
        self.poll_once()
        [submitted] = self.request()[1]
        self.assertEqual(submitted["investigation"], "submitted")
        self.assertIsNone(submitted["error"])
        self.assertEqual(self.settlements(), [{"threadId": "mcp:trial", "action": "settle"}])
        self.holds.clear()
        self.engine.t3._call.side_effect = call
        with patch.dict(self.engine.settings.return_value, auto_settle=False):
            self.setup_app()
            self.poll_once()
            self.assertEqual(len(self.settlements()), 1)
        self.setup_app()
        self.poll_once()
        self.setup_app()
        self.poll_once()
        self.assertEqual(self.settlements(), [{"threadId": "mcp:trial", "action": "settle"}] * 2)
        self.assertEqual(len(self.submissions), 1)

    def test_follow_up_started_during_approval_stays_open(self):
        self.investigation()
        [item] = self.request()[1]
        self.assertEqual(self.request(dict(action="approve_manual", token=item["token"]))[0], 202)
        deliver = self.backend.side_effect

        def follow_up(action, **args):
            result = deliver(action, **args)
            if action == "confirm_manual":
                self.thread.update(status="running", latestRunId="next", activeRunId="next")
            return result

        self.backend.side_effect = follow_up
        self.poll_once()
        self.thread.update(status="completed", activeRunId=None)
        self.setup_app()
        self.poll_once()
        self.assertEqual(len(self.submissions), 1)
        self.assertEqual(self.settlements(), [])

    def test_auto_settle_off_leaves_an_approved_investigation_open(self):
        self.investigation()
        self.engine.settings.return_value["auto_settle"] = False
        [item] = self.request()[1]
        self.assertEqual(self.request(dict(action="approve_manual", token=item["token"]))[0], 202)
        self.poll_once()
        self.engine.settings.return_value["auto_settle"] = True
        self.setup_app()
        self.poll_once()
        self.assertEqual(len(self.submissions), 1)
        self.assertEqual(self.settlements(), [])

    def test_adopting_a_lost_launch_does_not_mistake_a_follow_up_for_the_original_run(self):
        self.investigation(adopt=True)
        [item] = self.request()[1]
        self.assertTrue(item["token"], "An adopted investigation must retain its original completed report")
        self.assertEqual(self.request(dict(action="approve_manual", token=item["token"]))[0], 202)
        self.app.worker._actions()
        self.assertEqual(len(self.submissions), 1)

    def test_status_uses_completed_reports_across_pages_and_handles_a_missing_page(self):
        self.investigation()
        self.thread.update(latestRunId="next", runCount=2)
        follow = dict(self.run, runId="next", ordinal=2)
        history = dict(thread=self.thread, recentRuns=[follow, self.run])
        pages = {-1: dict(history, hasMore=True, nextPosition=5,
                          items=[{"type": "user_message"}, self.report, dict(self.report, text="")]),
                 5: dict(history, hasMore=False, items=[dict(self.report, runId="next")])}
        self.engine.t3._call.side_effect = lambda tool, args, **kwargs: pages[args["afterPosition"]]
        [item] = self.request()[1]
        self.assertTrue(item["token"], "A paged history still contains both final reports")
        pages[-1]["hasMore"] = False
        [missing] = self.request()[1]
        self.assertFalse(missing["token"])

    def test_refresh_overlapping_submission_cannot_offer_a_stale_approval(self):
        from concurrent.futures import ThreadPoolExecutor

        self.investigation()
        [item] = self.request()[1]
        action = dict(action="approve_manual", token=item["token"])
        self.assertEqual(self.request(action)[0], 202)
        started, release = threading.Event(), threading.Event()

        def read(tool, args, **kwargs):
            if not started.is_set():
                started.set()
                self.assertTrue(release.wait(4))
            return self.history

        self.engine.t3._call.side_effect = read
        with ThreadPoolExecutor(max_workers=1) as pool:
            refresh = pool.submit(self.request)
            try:
                self.assertTrue(started.wait(2))
                self.app.worker._actions()
            finally:
                release.set()
            status, (result,) = refresh.result(timeout=3)
        self.assertEqual(status, 200)
        self.assertFalse(result["token"], "The write completed during the list refresh")
        self.assertEqual(self.request()[1][0]["investigation"], "submitted")
        self.assertEqual(len(self.submissions), 1)

    def test_pre_upgrade_link_stays_available_without_allowing_submission_or_relaunch(self):
        self.investigation()
        [record] = (self.home / "security" / "investigations").glob("*.json")
        old = json.loads(record.read_text())
        record.write_text(json.dumps({"ticket": old["ticket"], "thread": old["thread"]}))
        self.setup_app()
        [legacy] = self.request()[1]
        self.assertEqual(legacy.get("thread"), old["thread"])
        self.assertEqual(legacy["investigation"], "unverified")
        self.assertFalse(legacy["token"] or legacy["investigation_token"])

    def test_completed_investigation_explains_why_confirmation_is_unavailable(self):
        self.investigation()
        settings = self.engine.settings.return_value
        for target, change, reason in [(settings, {"paused": True}, "paused"),
                                       (settings, {"dry_run": True}, "dry run"),
                                       (self.manual, {"sent": 0}, "delivery"),
                                       (self.manual, {"manual": False}, "GitHub")]:
            with self.subTest(change=change), patch.dict(target, change):
                [item] = self.request()[1]
                self.assertIsNone(item["token"])
                self.assertIn(reason, item.get("summary", ""))

    def test_auto_merge_is_current_for_the_confirmation_and_status_errors_are_isolated(self):
        self.investigation()
        self.manual["auto_merge"] = False
        [before] = self.request()[1]
        self.assertIs(before.get("auto_merge"), False)
        self.manual["auto_merge"] = True
        [after] = self.request()[1]
        self.assertIs(after["auto_merge"], True)
        self.assertNotEqual(before["token"], after["token"])
        self.assertEqual(self.request(dict(action="approve_manual", token=before["token"]))[0], 409)
        self.holds.append(dict(self.row, repo="ce"))
        self.engine.t3._call.side_effect = TimeoutError("private response")
        status, rows = self.request()
        self.assertEqual(status, 200)
        unavailable, local = rows
        self.assertEqual(unavailable["investigation"], "unverified")
        self.assertIsNone(unavailable["token"])
        self.assertNotIn("private response", json.dumps(rows))
        self.assertTrue(local["token"])
        self.assertEqual(self.request(dict(action="approve_manual", token=after["token"]))[0], 409)

    def test_unreadable_investigation_cannot_hide_other_holds_or_allow_a_new_action(self):
        self.investigation()
        self.holds.append(dict(self.row, repo="ce"))
        [record] = (self.home / "security" / "investigations").glob("*.json")
        record.write_text("{")
        status, rows = self.request()
        self.assertEqual(status, 200)
        invalid, local = rows
        self.assertEqual(invalid["investigation"], "unverified")
        self.assertFalse(invalid.get("token") or invalid.get("investigation_token"))
        self.assertTrue(local["token"])

    def test_slow_t3_does_not_hide_other_reviews_or_block_canceling_a_stale_grant(self):
        from concurrent.futures import ThreadPoolExecutor, wait

        self.investigation()
        [item] = self.request()[1]
        self.holds.append(dict(self.row, repo="ce"))
        release = threading.Event()
        self.engine.t3._call.side_effect = lambda *args, **kwargs: release.wait(5)
        with ThreadPoolExecutor(max_workers=1) as pool:
            refresh = pool.submit(self.request)
            try:
                completed, _ = wait([refresh], timeout=3.5)
                self.assertIn(refresh, completed, "Security must stay usable while T3 is unresponsive")
                status, (stalled, local) = refresh.result()
                self.assertEqual(status, 200)
                self.assertIsNone(stalled["token"])
                self.assertTrue(local["token"])
                self.assertEqual(self.request(dict(action="approve_manual", token=item["token"]))[0], 409)
            finally:
                release.set()

    def test_completed_investigation_allows_only_a_separate_pinned_manual_approval(self):
        self.investigation()
        [item] = self.request()[1]
        self.assertTrue(item["token"], "a completed report needs an explicit manual confirmation")
        self.assertEqual(item["status"], "external")
        self.assertEqual(item["investigation"], "complete")
        self.assertFalse(item.get("investigation_token"))
        self.assertEqual(self.submissions, [])
        self.assertEqual(self.request(dict(action="approve", token=item["token"]))[0], 409)
        confirm = dict(action="approve_manual", token=item["token"])
        self.assertEqual(self.request(confirm, origin="https://elsewhere.invalid")[0], 403)
        self.assertEqual(self.request(confirm)[0], 202)
        self.assertEqual(self.request(confirm)[0], 409)
        self.assertEqual(self.submissions, [])
        self.app.worker._actions()
        [submission] = self.submissions
        self.assertEqual(submission, dict(repo="vpc", number=123, head=self.head, hold=7,
                                          base="b" * 40, ticket=submission["ticket"], reason="binary",
                                          auto_merge=False))
        self.setup_app()
        [after] = self.request()[1]
        self.assertIsNone(after["token"])
        self.assertEqual(after["investigation"], "submitted")
        self.assertEqual(after["thread"], item["thread"])

    def test_unverified_investigation_has_no_grant_and_a_queued_approval_is_rechecked(self):
        self.investigation()
        for target, change in [(self.thread, {"status": "running"}), (self.thread, {"pendingRequestCount": 1}),
                               (self.thread, {"projectId": "elsewhere"}), (self.thread, {"latestRunId": "second"}),
                               (self.thread, {"runtimeMode": "full-access"}), (self.thread, {"runCount": 2}),
                               (self.thread, {"pendingBackgroundTasks": [{"kind": "command"}]}),
                               (self.report, {"sourceThreadId": "different"}), (self.report, {"createdBy": "user"}),
                               (self.run, {"status": "failed"}), (self.run, {"executedModel": "other"}),
                               (self.report, {"runId": "other"}), (self.report, {"text": " "}),
                               (self.manual, {"alert": 8}), (self.manual, {"sent": 0}),
                               (self.manual, {"manual": False, "reason": "unsure"}),
                               (self.watch, {"enabled": False}), (self.engine.settings.return_value, {"dry_run": True})]:
            with self.subTest(change=change), patch.dict(target, change):
                [item] = self.request()[1]
                self.assertIsNone(item["token"])
        for target, change in [(self.engine.settings.return_value, {"dry_run": True}),
                               (self.thread, {"status": "interrupted"})]:
            [item] = self.request()[1]
            self.assertTrue(item["token"])
            self.assertEqual(self.request(dict(action="approve_manual", token=item["token"]))[0], 202)
            with patch.dict(target, change):
                self.app.worker._actions()
            self.assertEqual(self.submissions, [])

    def test_follow_up_must_finish_and_cannot_replace_the_original_report_or_reuse_a_grant(self):
        self.investigation()
        [first] = self.request()[1]
        self.assertTrue(first["token"])
        self.assertEqual(self.request(dict(action="approve_manual", token=first["token"]))[0], 202)
        self.thread.update(latestRunId="next", runCount=2)
        follow = dict(self.run, runId="next", ordinal=2)
        self.history["recentRuns"].insert(0, follow)
        self.history["items"].append(dict(self.report, runId="next"))
        self.app.worker._actions()
        self.assertEqual(self.submissions, [])
        [current] = self.request()[1]
        self.assertTrue(current["token"], "A successful follow-up should leave the completed investigation usable")
        self.assertNotEqual(first["token"], current["token"])
        for obj, change in [(self.run, {"status": "failed"}), (self.report, {"text": ""}),
                            (follow, {"status": "running"}), (self.thread, {"activeRunId": "next"})]:
            with self.subTest(change=change), patch.dict(obj, change):
                [unverified] = self.request()[1]
                self.assertFalse(unverified["token"])

    def test_new_hold_and_uncertain_submission_cannot_reuse_a_completed_investigation(self):
        self.investigation()
        [item] = self.request()[1]
        self.assertTrue(item["token"])
        self.manual["alert"] += 1
        [replacement] = self.request()[1]
        self.assertFalse(replacement["token"])
        self.assertTrue(replacement["investigation_token"])
        self.assertEqual(self.request(dict(action="approve_manual", token=item["token"]))[0], 409)
        self.manual["alert"] -= 1
        [original] = self.request()[1]
        self.assertTrue(original["token"])
        self.assertNotEqual(original["token"], item["token"])
        call = self.backend.side_effect

        def lost_reply(action, **args):
            receipt = call(action, **args)
            if action == "confirm_manual":
                self.manual["attempted"] = True
                raise TimeoutError()
            return receipt

        self.backend.side_effect = lost_reply
        self.assertEqual(self.request(dict(action="approve_manual", token=original["token"]))[0], 202)
        self.app.worker._actions()
        self.setup_app()
        self.poll_once()
        [after] = self.request()[1]
        self.assertEqual(after["investigation"], "uncertain")
        self.assertEqual(self.settlements(), [])
        self.assertIsNone(after["token"])
        self.assertFalse(after.get("investigation_token"))
        self.assertEqual(len(self.submissions), 1)

    def test_investigation_grants_expire_on_refresh_and_retry_adopts_a_lost_launch(self):
        self.enable()
        self.engine.settings.return_value["repos"]["github:CrazyEggInc/ce"]["t3_project"] = "home"
        external = dict(self.row, repo="ce", hold=None, reason="unsure", alert=3, base="b" * 40)
        self.holds[:] = [external]
        token = self.request()[1][0].get("investigation_token")
        self.assertTrue(token)
        self.holds.clear()
        self.assertEqual(self.request(), (200, []))
        self.assertEqual(self.request(dict(action="investigate", token=token))[0], 409)
        self.holds.append(external)
        self.t3.launch.side_effect = [TimeoutError(), {"url": "t3-thread://v2/env/returned"}]
        for _ in range(2):
            token = self.request()[1][0]["investigation_token"]
            self.assertEqual(self.request(dict(action="investigate", token=token))[0], 202)
            self.app.worker._actions()
            self.setup_app()
            external["base"] = "c" * 40
        first, retry = self.t3.launch.call_args_list
        self.assertIn("b" * 40, first.kwargs["message"])
        self.assertEqual(first.kwargs["message"], retry.kwargs["message"])
        self.assertEqual(first.kwargs["client_request_id"], retry.kwargs["client_request_id"])
        self.assertEqual(self.request()[1][0]["thread"], "t3-thread://v2/env/returned")
        self.assertTrue(all(c.args[0] == "list" for c in self.backend.call_args_list))

    def test_slow_list_cannot_restore_an_action_removed_by_a_newer_refresh(self):
        from concurrent.futures import ThreadPoolExecutor

        self.enable()
        started = threading.Event()
        release = threading.Event()

        def fetch(action):
            self.assertEqual(action, "list")
            if started.is_set():
                return []
            started.set()
            self.assertTrue(release.wait(3))
            return self.holds

        self.backend.side_effect = fetch
        with ThreadPoolExecutor(max_workers=2) as pool:
            slow = pool.submit(self.request)
            self.assertTrue(started.wait(2))
            current = pool.submit(self.request)
            try:
                current.result(timeout=0.25)
            except TimeoutError:
                pass
            finally:
                release.set()
            self.assertEqual(current.result(timeout=2), (200, []))
            token = slow.result(timeout=2)[1][0]["token"]
        self.assertEqual(self.request({"action": "start", "token": token})[0], 409)

    def start(self):
        token = self.request()[1][0]["token"]
        action = {"action": "start", "token": token}
        self.assertEqual(self.request(action, origin="https://elsewhere.invalid")[0], 403)
        self.assertEqual(self.request(action)[0], 202)
        self.assertEqual(self.request(action)[0], 409)
        self.app.worker._actions()
        self.t3.launch.assert_called_once()
        selection = self.t3.launch.call_args.kwargs["selection"]
        self.assertEqual((selection.provider, selection.model, selection.effort),
                         ("claudeAgent", "claude-mythos-5-2", "high"))
        self.assertEqual(self.request()[1][0]["status"], "running")

    def test_completed_review_survives_time_restart_and_needs_fresh_confirmation(self):
        self.enable()
        self.start()
        (self.folder / "result").write_text(json.dumps(dict(decision="clean", summary="Reviewed everything")))
        self.setup_app()
        with patch("auto_review.security.time.time", return_value=4000000000):
            item = self.request()[1][0]
            self.assertEqual(item["status"], "clean")
            self.assertEqual(item["summary"], "Reviewed everything")
            self.assertFalse(any(c.args[0] == "confirm" for c in self.backend.call_args_list))
            action = {"action": "approve", "token": item["token"]}
            self.assertEqual(self.request(action)[0], 202)
            self.app.worker._actions()
            self.backend.assert_called_with("confirm", **self.row, base="b" * 40, ticket=self.folder.name)
            self.assertEqual(self.request(action)[0], 409)
            self.assertEqual(self.request()[1][0]["status"], "submitted")

    def test_changed_head_and_uncertain_results_cannot_be_approved(self):
        self.enable()
        self.start()
        for verdict in ("malicious", "unsure"):
            (self.folder / "result").write_text(json.dumps(dict(decision=verdict, summary="Check")))
            self.assertIsNone(self.request()[1][0]["token"])
        self.holds[:] = [dict(self.row, repo="ce", head="c"*40, hold=9)]
        item = self.request()[1][0]
        self.assertEqual(item["status"], "ready")
        self.assertEqual(self.request({"action":"approve", "token":item["token"]})[0], 409)

    def test_queued_confirmation_rechecks_dry_run_and_pause(self):
        self.enable()
        self.start()
        (self.folder / "result").write_text(json.dumps(dict(decision="clean", summary="Clean")))
        for flag in ("paused", "dry_run"):
            action = {"action": "approve", "token": self.request()[1][0]["token"]}
            self.assertEqual(self.request(action)[0], 202)
            with patch.dict(self.engine.settings.return_value, {flag: True}):
                self.app.worker._actions()
        self.assertFalse(any(c.args[0] == "confirm" for c in self.backend.call_args_list))

    def test_launch_failure_allows_an_immediate_retry(self):
        self.enable()
        self.t3.launch.side_effect = TimeoutError()
        token = self.request()[1][0]["token"]
        self.assertEqual(self.request({"action": "start", "token": token})[0], 202)
        self.app.worker._actions()
        self.setup_app()
        item = self.request()[1][0]
        self.assertEqual(item["status"], "failed")
        self.assertTrue(item["token"])
        self.assertNotEqual(item["token"], token)

    def test_only_a_started_github_write_blocks_retry_after_an_outage(self):
        self.enable()
        self.start()
        (self.folder / "result").write_text(json.dumps(dict(decision="clean", summary="Clean")))
        backend = self.backend.side_effect

        def outage(action, **args):
            if action == "confirm":
                raise TimeoutError()
            return backend(action, **args)

        self.backend.side_effect = outage
        token = self.request()[1][0]["token"]
        self.assertEqual(self.request({"action": "approve", "token": token})[0], 202)
        self.app.worker._actions()
        self.setup_app()
        item = self.request()[1][0]
        self.assertEqual(item["status"], "clean")
        self.assertTrue(item["token"])
        self.assertNotEqual(item["token"], token)
        (self.folder / "submission").touch()
        self.setup_app()
        item = self.request()[1][0]
        self.assertEqual(item["status"], "submitted")
        self.assertIsNone(item["token"])
