import unittest
from unittest.mock import patch

from auto_review.publish import harness
from auto_review.t3 import T3Client, T3Error
from auto_review.models import Selection
from tests.fakes import SELECTION


class LaunchIdentityTest(unittest.TestCase):
    request_id = "auto-review:db123abc:42:2"
    tag = "(review db123abc.42.2)"

    def launch(self, client):
        return client.launch(project="project-a", title="Review MR 7", message="Review brief",
                             selection=SELECTION, client_request_id=self.request_id, read_only=False)

    def test_adopts_single_thread_with_exact_instance_tag_suffix(self):
        threads = [
            {"threadId": "other-instance", "title": "Review MR 7 (review other.42.2)"},
            {"threadId": "not-a-suffix", "title": f"Review MR 7 {self.tag} follow-up"},
            {"threadId": "existing", "title": f"Review MR 7 {self.tag}",
             "latestRunId": "run-existing", "link": "t3-thread://existing"},
        ]
        client = T3Client()
        with patch.object(client, "_call", return_value={"threads": threads}) as call:
            result = self.launch(client)
        self.assertEqual(result, {"thread_id": "existing", "run_id": "run-existing",
                                  "url": "t3-thread://existing"})
        call.assert_called_once_with("t3_thread_list", {
            "projectId": "project-a", "titleContains": self.tag, "includeSubagents": False, "limit": 100,
        })

    def test_duplicate_instance_tags_raise_instead_of_adopting_or_launching(self):
        client = T3Client()
        threads = [{"threadId": thread_id, "title": f"Review {self.tag}"} for thread_id in ("one", "two")]
        with patch.object(client, "_call", return_value={"threads": threads}) as call:
            with self.assertRaises(T3Error):
                self.launch(client)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(call.call_args.args[0], "t3_thread_list")

    def test_no_matching_tag_launches_with_instance_tag_appended_to_title(self):
        client = T3Client()
        responses = {
            "t3_thread_list": {"threads": [
                {"threadId": "old", "title": "Review MR 7 (review other.42.2)"},
                {"threadId": "follow-up", "title": f"Review {self.tag} follow-up"},
            ]},
            "orchestrator_capabilities": {"providers": []},
            "t3_thread_launch": {"threadId": "new", "runId": "run-new", "link": "t3-thread://new"},
        }
        with patch.object(client, "_call", side_effect=lambda tool, args: responses[tool]) as call:
            result = self.launch(client)
        self.assertEqual(result, {"thread_id": "new", "run_id": "run-new", "url": "t3-thread://new"})
        [launch] = [c for c in call.call_args_list if c.args[0] == "t3_thread_launch"]
        self.assertEqual(launch.args[1]["runtimeMode"], "full-access")
        self.assertEqual(launch.args[1]["interactionMode"], "default")
        self.assertEqual(launch.args[1]["title"], f"Review MR 7 {self.tag}")
        self.assertEqual(launch.args[1]["clientRequestId"], self.request_id)

    def test_opencode_effort_goes_in_its_variant_option(self):
        client = T3Client()
        opencode = {"providerInstanceId": "opencode", "canRunChildTask": True, "models": [
            {"id": "cliproxy/claude-opus-5-5", "options": [{"id": "variant", "values": ["low", "high"]}]},
        ]}
        responses = {
            "t3_thread_list": {"threads": []},
            "orchestrator_capabilities": {"providers": [opencode]},
            "t3_thread_launch": {"threadId": "new"},
        }
        selection = Selection("opencode", "cliproxy/claude-opus-5-5", "high")
        with patch.object(client, "_call", side_effect=lambda tool, args: responses[tool]) as call:
            client.launch(project="project-a", title="Review MR 7", message="Review brief",
                          selection=selection, client_request_id=self.request_id, read_only=False)
            catalog = client.catalog()
        [launch] = [c for c in call.call_args_list if c.args[0] == "t3_thread_launch"]
        self.assertEqual(launch.args[1]["modelSelection"]["options"], [{"id": "variant", "value": "high"}])
        self.assertEqual(catalog[0]["models"][0]["efforts"], ["low", "high"])


    def test_antigravity_effort_goes_in_its_thought_level_option(self):
        client = T3Client()
        antigravity = {"providerInstanceId": "antigravity", "canRunChildTask": True, "models": [
            {"id": "gemini-4-neon", "options": [{"id": "thought_level", "values": ["low", "high", "xhigh"]}]},
        ]}
        responses = {
            "t3_thread_list": {"threads": []},
            "orchestrator_capabilities": {"providers": [antigravity]},
            "t3_thread_launch": {"threadId": "new"},
        }
        selection = Selection("antigravity", "gemini-4-neon", "xhigh")
        with patch.object(client, "_call", side_effect=lambda tool, args: responses[tool]) as call:
            client.launch(project="project-a", title="Review MR 7", message="Review brief",
                          selection=selection, client_request_id=self.request_id, read_only=False)
            catalog = client.catalog()
        [launch] = [c for c in call.call_args_list if c.args[0] == "t3_thread_launch"]
        self.assertEqual(launch.args[1]["modelSelection"]["options"], [{"id": "thought_level", "value": "xhigh"}])
        self.assertEqual(catalog[0]["models"][0]["efforts"], ["low", "high", "xhigh"])


class HarnessNameTest(unittest.TestCase):
    def test_native_providers_map_to_their_harness_names(self):
        self.assertEqual(harness("claudeAgent"), "Claude Code harness")
        self.assertEqual(harness("codex"), "Codex harness")
        self.assertEqual(harness("antigravity"), "Antigravity harness")
        self.assertEqual(harness("grok"), "Grok harness")


class LinkTest(unittest.TestCase):
    def test_link_attaches_review_url_and_accepts_already_linked_response(self):
        client = T3Client()
        for already_linked in (False, True):
            with self.subTest(already_linked=already_linked):
                with patch.object(client, "_call", return_value={"alreadyLinked": already_linked}) as call:
                    self.assertIsNone(client.link("thread-7", "https://forge.invalid/7"))
                call.assert_called_once_with("link_pull_request", {
                    "threadId": "thread-7", "url": "https://forge.invalid/7",
                })


class UsageLimitReadTest(unittest.TestCase):
    def test_a_limit_with_an_impossible_reset_time_is_limited_without_one(self):
        for message in ("usage limit resets 7:99pm (UTC)", "usage limit resets Feb 31, 7pm (UTC)",
                        "usage limit resets 25pm (UTC)", "usage limit reached"):
            with self.subTest(message=message):
                client = T3Client()
                with patch.object(client, "_call", side_effect=[
                        {"thread": {"status": "failed"}},
                        {"items": [{"type": "error", "text": message}]}]):
                    state = client.read("thread-1")
                self.assertEqual((state.status, state.limit_reset), ("limited", None))

    def test_antigravity_quota_error_reads_relative_reset_from_assistant_message(self):
        from datetime import UTC, datetime

        client = T3Client()
        fixed_now = datetime(2026, 12, 17, 14, 0, 25, tzinfo=UTC)
        items = [
            {"type": "assistant_message", "runId": "run-1",
             "text": "⚠ Individual quota reached. Please upgrade your subscription to increase your limits. Resets in 3h14m41s."},
            {"type": "error", "runId": "run-1",
             "text": "You have reached your Antigravity quota for this period."},
        ]
        with patch.object(client, "_call", side_effect=[
                {"thread": {"status": "failed"}},
                {"items": items}]), \
             patch("auto_review.t3.datetime") as fake_dt:
            fake_dt.now.return_value = fixed_now
            state = client.read("thread-1")
        self.assertEqual(state.status, "limited")
        self.assertEqual(state.limit_reset, "2026-12-17T17:15:06Z")

    def test_non_limit_error_is_not_turned_into_limited_by_earlier_assistant_warning(self):
        client = T3Client()
        items = [
            {"type": "assistant_message", "runId": "run-1",
             "text": "⚠ Individual quota reached. Resets in 3h14m41s."},
            {"type": "error", "runId": "run-2", "text": "provider crashed"},
        ]
        with patch.object(client, "_call", side_effect=[
                {"thread": {"status": "failed"}},
                {"items": items}]):
            state = client.read("thread-1")
        self.assertEqual(state.status, "failed")
        self.assertEqual(state.error, "provider crashed")

    def test_relative_reset_anchors_to_warning_timestamp_not_poll_time(self):
        from datetime import UTC, datetime

        poll_time = datetime(2026, 12, 17, 18, 0, 0, tzinfo=UTC)
        for warning_ts in ("2026-12-17T14:00:00Z", "2026-12-17T15:00:00+01:00"):
            with self.subTest(warning_ts=warning_ts):
                client = T3Client()
                items = [
                    {"type": "assistant_message", "runId": "run-1", "updatedAt": warning_ts,
                     "text": "⚠ Individual quota reached. Resets in 3h."},
                    {"type": "error", "runId": "run-1", "updatedAt": "2026-12-17T14:00:05Z",
                     "text": "You have reached your Antigravity quota for this period."},
                ]
                with patch.object(client, "_call", side_effect=[
                        {"thread": {"status": "failed", "latestRunId": "run-1", "updatedAt": "2026-12-17T14:00:05Z"}},
                        {"items": items}]), \
                     patch("auto_review.t3.datetime") as fake_dt:
                    fake_dt.now.return_value = poll_time
                    fake_dt.fromisoformat.side_effect = datetime.fromisoformat
                    state = client.read("thread-1")
                self.assertEqual(state.status, "limited")
                self.assertEqual(state.limit_reset, "2026-12-17T17:00:00Z")

    def test_nullable_error_run_id_uses_latest_run_id_and_ignores_earlier_run_warning(self):
        from datetime import UTC, datetime

        client = T3Client()
        items = [
            {"type": "assistant_message", "runId": "run-1", "updatedAt": "2026-12-17T10:00:00Z",
             "text": "⚠ Individual quota reached. Resets in 3h."},
            {"type": "error", "runId": "run-1", "updatedAt": "2026-12-17T10:00:05Z",
             "text": "You have reached your Antigravity quota for this period."},
            {"type": "error", "runId": None, "updatedAt": "2026-12-17T15:00:00Z",
             "text": "You have reached your Antigravity quota for this period."},
        ]
        with patch.object(client, "_call", side_effect=[
                {"thread": {"status": "failed", "latestRunId": "run-2", "updatedAt": "2026-12-17T15:00:00Z"}},
                {"items": items}]), \
             patch("auto_review.t3.datetime") as fake_dt:
            fake_dt.now.return_value = datetime(2026, 12, 17, 15, 0, 10, tzinfo=UTC)
            fake_dt.fromisoformat.side_effect = datetime.fromisoformat
            state = client.read("thread-1")
        self.assertEqual(state.status, "limited")
        self.assertIsNone(state.limit_reset)

    def test_missing_error_and_latest_run_id_declines_ambiguous_warning(self):
        client = T3Client()
        items = [
            {"type": "assistant_message", "runId": "run-1", "updatedAt": "2026-12-17T10:00:00Z",
             "text": "⚠ Individual quota reached. Resets in 3h."},
            {"type": "error", "text": "You have reached your Antigravity quota for this period."},
        ]
        with patch.object(client, "_call", side_effect=[
                {"thread": {"status": "failed"}},
                {"items": items}]):
            state = client.read("thread-1")
        self.assertEqual(state.status, "limited")
        self.assertIsNone(state.limit_reset)
