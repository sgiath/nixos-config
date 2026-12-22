import http.client
import json
import threading
from http.server import HTTPServer
from types import SimpleNamespace

from auto_review.engine import ActionError
from auto_review.server import App, NotFound, _handler
from tests.fakes import REPO, change
from tests.thread_case import ThreadCase


class RemovedRepoTest(ThreadCase):
    def setUp(self):
        super().setUp()
        settings = SimpleNamespace(get=lambda: self.config)
        self.app = App(self.engine, self.store, settings, self.t3, 0)

    def test_history_pages_only_configured_repos_without_erasing_old_attempts(self):
        retained = self.other_repo()
        first = self.claim(retained)
        self.engine.cancel(first)
        old = self.claim()
        self.engine.cancel(old)
        previous = self.config["repos"].pop(REPO)
        page = self.app.reviews({"view": "history", "limit": "1"})
        self.assertEqual([r["id"] for r in page], [first])
        self.assertEqual(self.app.reviews({"view": "history", "repo": REPO}), [])
        with self.assertRaises(NotFound):
            self.app.review(old)
        self.config["repos"][REPO] = previous
        self.assertEqual(self.app.review(old)["status"], "cancelled")

    def test_a_stale_retry_cannot_requeue_a_removed_repo(self):
        old = self.claim()
        self.engine.cancel(old)
        del self.config["repos"][REPO]
        with self.assertRaises(ActionError):
            self.engine.retry(old)
        self.assertEqual((self.row(old)["status"], self.row(old)["attempt"]), ("cancelled", 1))
        with self.assertRaises(NotFound):
            self.app.action(old, "retry")

    def test_removal_cancels_pending_work_but_keeps_other_repos_running(self):
        running = self.start()
        queued = self.claim(change(number=8))
        thread = self.row(running)["thread_id"]
        other = self.other_repo()
        self.github.add(other)
        del self.config["repos"][REPO]
        self.journal.clear()
        self.engine.tick()
        self.assertEqual([self.row(i)["status"] for i in (running, queued)], ["cancelled", "cancelled"])
        self.assertEqual([t for t, _ in self.t3.stops], [thread])
        self.assertNotIn(("candidates", "gitlab", "team/service"), self.journal)
        self.assertEqual(self.rows(other)[0]["status"], "running")

    def test_disputed_thread_cannot_receive_a_late_reply(self):
        self.posted()
        self.set_status("disputed")
        key = self.key()
        self.assertEqual(len(self.app.threads()), 1)
        del self.config["repos"][REPO]
        self.assertEqual(self.app.threads(), [])
        with self.assertRaises(ActionError):
            self.engine.reply_thread(key, "Late reply")
        self.assertEqual(self.forge.replies, [])

    def test_removed_repo_is_excluded_from_events_without_hiding_service_failures(self):
        other = self.other_repo()
        watched = self.claim(other)
        removed = self.claim()
        self.engine.record("warn", "worker failed")
        self.engine.record("warn", "retry failed", review_id=watched)
        self.engine.record("warn", f"discovery in {other.repo} failed: timed out")
        self.engine.record("warn", "could not post", review_id=removed)
        self.engine.record("warn", f"discovery in {REPO} failed: timed out")
        self.engine.record("warn", "ForgeError: GET projects/team%2Fservice/merge_requests/3: not found")
        del self.config["repos"][REPO]
        status, events = self.events(3)
        self.assertEqual(status, 200)
        self.assertEqual([e["message"] for e in events],
                         [f"discovery in {other.repo} failed: timed out", "retry failed", "worker failed"])

    def test_removal_leaves_finished_threads_alone(self):
        self.config["auto_settle"] = False
        old = self.start()
        self.finish(old)
        del self.config["repos"][REPO]
        self.config["auto_settle"] = True
        self.engine.tick()
        self.assertEqual(self.t3.settles, [])
        self.assertFalse(self.row(old)["settled"])

    def events(self, limit):
        with HTTPServer(("127.0.0.1", 0), lambda *args: handler(*args)) as server:
            self.app.port = server.server_port
            handler = _handler(self.app)
            server.timeout = 3
            thread = threading.Thread(target=server.handle_request)
            thread.start()
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            try:
                connection.request("GET", f"/api/events?limit={limit}")
                response = connection.getresponse()
                return response.status, json.loads(response.read())
            finally:
                connection.close()
                thread.join(4)
