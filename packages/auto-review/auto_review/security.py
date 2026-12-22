"""Explicit, revision-bound security reviews on the auto-review worker."""

import json
import logging
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

from .models import Selection

log = logging.getLogger("auto-review")
MODEL = Selection("claudeAgent", "claude-mythos-5-2", "high")


class Refused(Exception):
    pass


class Security:
    def __init__(self, engine):
        self.engine = engine
        self.adapter = Path.home() / ".local/lib/ce-review/local_review.py"
        self.results = Path.home() / ".local/state/ce-review/local"
        self.state = engine.runs.parent / "security"
        self.lock = threading.RLock()
        self.refresh_lock = threading.Lock()
        self.pending = set()
        self.errors = {}
        self.grants = {}

    def call(self, operation, **args):
        if operation == "list" and not self.adapter.is_file():
            return []
        answer = subprocess.run([sys.executable, "-I", "-B", str(self.adapter), operation],
                                input=json.dumps(args).encode(), capture_output=True, timeout=180, check=True)
        result = json.loads(answer.stdout)
        if isinstance(result, dict) and "error" in result:
            raise Refused(result["error"])
        return result

    def path(self, row):
        return self.state / f"{row['number']}-{row['head']}-{int(row['hold'])}.json"

    def save(self, row, run):
        path = self.path(row)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(run))
        tmp.replace(path)

    def read(self, row):
        path = self.path(row)
        if not path.exists():
            return {}, "ready", ""
        run = json.loads(path.read_text())
        if run.get("submission"):
            return run, "submitted", run["submission"]
        if run.get("changed"):
            return run, "ready", "The reviewed changes have moved. Start a new review."
        directory = self.results / run["ticket"]
        if (directory / "submission").exists():
            return run, "submitted", "Approval delivery is uncertain. Check the review on GitHub."
        if (directory / "result").is_file():
            if json.loads((directory / "request").read_text()) != [row["number"], row["head"], run["base"]]:
                raise ValueError("Mismatched security review")
            answer = json.loads((directory / "result").read_text())
            return run, answer["decision"], answer["summary"]
        if run.get("launch_failed"):
            return run, "failed", "Could not confirm the launch. Check T3 before retrying."
        if time.time() - run["started"] > 3900:
            return run, "failed", "The review stopped without a verdict. Check the thread before retrying."
        progress = directory / "progress"
        return run, "running", progress.read_text() if progress.exists() else "Waiting for T3"

    def rows(self):
        with self.refresh_lock:
            return self._grant_actions(self.call("list"))

    def _grant_actions(self, rows):
        items = []
        with self.lock:
            grants = {}
            for row in rows:
                if row["repo"] != "ce" or row["hold"] is None:
                    items.append(dict(row, status="external", token=None))
                    continue
                key = (row["number"], row["head"])
                run, status, summary = self.read(row)
                action = {"ready": "start", "failed": "start", "clean": "approve"}.get(status)
                token = None
                if action and key not in self.pending:
                    binding = (row["hold"], run.get("ticket"), action)
                    previous = self.grants.get(key)
                    token = previous[1] if previous and previous[0] == binding else secrets.token_hex(24)
                    grants[key] = (binding, token)
                items.append(dict(row, status=status, summary=summary, thread=run.get("thread"),
                                  pending=key in self.pending, error=self.errors.get(key), token=token))
            self.grants = grants
        return items

    def enqueue(self, worker, number, head, body):
        key = (number, head)
        with self.lock:
            grant = self.grants.get(key)
            if (not grant or key in self.pending or body.get("token") != grant[1]
                    or body.get("action") != grant[0][2]):
                raise Refused("This action is stale. Refresh the review.")
            del self.grants[key]
            self.errors.pop(key, None)
            self.pending.add(key)
            worker.submit("security", key, grant[0])

    def execute(self, key, binding):
        number, head = key
        hold, ticket, action = binding
        row = dict(number=number, head=head, hold=hold)
        try:
            settings = self.engine.settings()
            if settings["paused"] or self.engine.quiet(self.engine.now())[0]:
                raise Refused("Reviews are paused or in quiet hours.")
            if not settings["repos"].get("github:CrazyEggInc/ce", {}).get("enabled"):
                raise Refused("Enable the repository before reviewing.")
            run, state, _ = self.read(row)
            if run.get("ticket") != ticket:
                raise Refused("This review was replaced.")
            if action == "start" and state in ("ready", "failed"):
                self.start(row)
            elif action == "approve" and state == "clean" and not settings["dry_run"]:
                self.confirm(row, run)
            else:
                raise Refused("Approval requires a current clean review and live mode.")
            self.engine.record("info", f"security review #{number} at {head[:10]} · {action}")
        except Exception as exc:
            message = str(exc) if isinstance(exc, Refused) else f"Could not verify {action} ({type(exc).__name__})."
            with self.lock:
                self.errors[key] = message
            self.engine.record("warn", f"security review #{number} · {message}")
        finally:
            with self.lock:
                self.pending.remove(key)

    def start(self, row):
        ticket = secrets.token_hex(16)
        info = self.call("prepare", **row, ticket=ticket)
        run = dict(base=info["base"], ticket=ticket, started=time.time())
        self.save(row, run)
        try:
            thread = self.engine.t3.launch(
                project=info["project"], title=f"Security review #{row['number']} at {row['head'][:10]}",
                message=info["message"], selection=MODEL,
                client_request_id=f"auto-review:security:{row['number']}:{ticket}",
            )
            run["thread"] = thread["url"]
        except Exception:
            run["launch_failed"] = True
            self.save(row, run)
            raise
        self.save(row, run)

    def confirm(self, row, run):
        result = self.call("confirm", **row, base=run["base"], ticket=run["ticket"])
        if result.get("changed") is True:
            run["changed"] = True
        elif result.get("submitted") is True:
            run["submission"] = "Approval submitted. Waiting for the security check."
        else:
            raise Refused("Could not verify the approval. Check GitHub.")
        self.save(row, run)
