import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

from auto_review.server import App, _handler
from auto_review.t3 import T3Client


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
        self.engine.settings.return_value = {"paused": False, "dry_run": False,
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

    def test_investigation_grants_expire_on_refresh_and_retry_adopts_a_lost_launch(self):
        self.enable()
        self.engine.settings.return_value["repos"]["github:CrazyEggInc/ce"]["t3_project"] = "home"
        external = dict(self.row, repo="ce", hold=None, reason="unsure")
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
        first, retry = self.t3.launch.call_args_list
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
