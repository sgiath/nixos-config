"""sgiath's threads after the comment: watch them for replies and fixes, apply the reviewer's judgment of each, and
settle the review once every thread is fixed or answered.

A thread is tracked from the moment the service posts it (store `threads`). While it is `open` or `disputed` the
poll reads it; a reply by anyone but sgiath, or a new head that no normal review will look at, queues a `follow_up`
review at the MR's current head, and every review of a new head judges the open threads too. `fixed` and `answered`
threads get a short reply and are resolved; `disputed` ones wait for sgiath's decision in the UI.

The service's own automated replies are not evidence: `notes()` below always skips them, so a reply the service
posted is never mistaken for an answer and never changes which reply it would post. Notes are compared by id, author
and body, so an edited reply counts as new.
"""

import hashlib
import json
from dataclasses import dataclass, field, replace
from datetime import UTC
from pathlib import Path

from . import bundle
from .forge.base import ApprovalRetry, ApprovalRevokeFailed, ApprovalStale, ForgeError
from .models import Note, Selection, Thread, Verdict
from .note import REPLY_END, own_markers, reply_body, reply_marker
from .rules import OPEN, eligibility, moved
from .settings import CONTRACT, repo_view
from .store import ACTIVE, SETTLED, WATCHED


@dataclass
class Applied:
    """What applying a verdict's judgments did: disputed and failed threads as readable lines, settled count, and
    the forge thread ids resolved by this call."""

    disputed: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    settled: int = 0
    resolved: set[str] = field(default_factory=set)


class Threads:
    def __init__(self, engine):
        self.engine = engine
        self._wait_logged: dict[tuple[str, int], str] = {}

    # The poll

    def scan(self, settings: dict) -> None:
        """For every MR with an open or disputed thread: close tracking when the MR is closed, settle or stop watching
        threads resolved on the forge, stop follow-ups of an old head, mark sgiath's own replies seen, and queue one
        follow-up for new replies by others, or for a new head no normal review will look at, unless a review of
        the MR is active (it, or the next poll, judges them)."""
        for repo_id, number in self.engine.store.watched():
            repo = settings["repos"].get(repo_id)
            if repo and repo["enabled"]:
                self.engine._guard(None, lambda r=repo_id, n=number: self._scan(settings, r, n))
        for repo_id, number in self.engine.store.deferred():
            self.engine._guard(None, lambda r=repo_id, n=number: self.reconsider(r, n))

    def _scan(self, settings: dict, repo_id: str, number: int) -> None:
        engine, store = self.engine, self.engine.store
        if store.has_pending_approval(repo_id, number):
            return
        repo = repo_view(settings, repo_id)
        forge, me = engine.forges[repo["forge"]], engine.me(repo["forge"])
        change = forge.change(repo["path"], number, me)
        tracked = store.threads(repo_id, number, WATCHED)
        if change.state not in OPEN:
            for item in tracked:
                store.update_thread(repo_id, number, item["marker"], status="closed", updated_at=self._now())
            return
        for row in store.for_mr(repo_id, number):
            if row["status"] in ACTIVE and row["status"] != "launching" and row["kind"] == "follow_up" and moved(row, change):
                engine._supersede(row, f"superseded by @{change.head_sha[:8]}")
        rows = store.for_mr(repo_id, number)
        active = any(r["status"] in ACTIVE for r in rows)
        threads = forge.threads(repo["path"], number)
        if self.sync_reopened(repo_id, number, threads):
            tracked = store.threads(repo_id, number, WATCHED)
        found = self._locate(repo_id, number, tracked, threads, me)
        pending, settled = [], False
        for item in tracked:
            thread = found.get(item["marker"])
            if thread is None:
                continue
            if thread.resolved:
                self._resolved(item, thread, me)
                settled = True
                continue
            others = [n for n in notes(thread, me) if n.author.casefold() != me.casefold()]
            if digest(others) == (item["seen"] or ""):
                continue  # sgiath's own notes only count as seen
            if not others:  # the replies were deleted
                store.update_thread(repo_id, number, item["marker"], seen=None, updated_at=self._now())
            elif not active:
                # Keyed by every note, the status and the stale judgments: a follow-up left stale while others'
                # notes are unjudged is redone.
                key = digest(notes(thread, me), item["status"], str(item["skips"]))
                pending.append(f"{others[-1].id}@{key[:8]}")
        remaining = bool(store.threads(repo_id, number, WATCHED))
        if settled:
            if not remaining:
                for row in rows:
                    if row["status"] in ("queued", "running", "limited") and row["kind"] == "follow_up":
                        engine._supersede(row, "every watched thread was resolved on the forge")
                rows = store.for_mr(repo_id, number)
                active = any(r["status"] in ACTIVE for r in rows)
            self.reconsider(repo_id, number)
        # A pushed fix with nobody replying: discovery reviews the new head only while a review is requested.
        new_head = bool(rows) and rows[-1]["head_sha"] != change.head_sha
        if active or not remaining or not (pending or (new_head and eligibility(change, repo["rules"], me).action == "skip")):
            return
        review_id = store.claim(
            change, forge=repo["forge"], path=repo["path"], selection=Selection(**repo["reviewer"]),
            contract=CONTRACT, now=self._now(), kind="follow_up", trigger=",".join(sorted(pending)) or "head",
        )
        if review_id:
            reason = (f"{len(pending)} new repl{'y' if len(pending) == 1 else 'ies'}" if pending
                      else f"new head @{change.head_sha[:8]}")
            engine.record("info", f"queued a follow-up on {reason} in {bundle.ref(repo['forge'], repo['path'], number)}",
                          review_id=review_id)

    def _resolved(self, item: dict, thread: Thread, me: str) -> None:
        """Resolved on the forge: by the service itself when a settling write was in flight on the notes the thread
        still has (its answer was lost), else acknowledged as `resolved_elsewhere` so the review can move forward."""
        store = self.engine.store
        status, _, version = (item["pending"] or "").partition("@")
        if status and version == digest(notes(thread, me)):
            store.update_thread(item["repo"], item["number"], item["marker"], status=status, pending=None,
                                proposed_reply=None, updated_at=self._now())
            return
        store.update_thread(item["repo"], item["number"], item["marker"], status="resolved_elsewhere", pending=None,
                            proposed_reply=None, updated_at=self._now())
        self.engine.record("info", f"{item['finding_id']} of review {item['review_id']} was resolved on the forge;"
                                   " acknowledged", review_id=item["review_id"])

    # What a review reads

    def snapshot(self, row: dict, threads: list[Thread], me: str) -> tuple[list[dict], list[dict]]:
        """(own, settled) for the run directory: the open/disputed threads still unresolved on the forge, which the
        reviewer must judge, with every note; and the threads already fixed, answered, accepted or resolved on the
        forge, which are decided. `status` and `version` (digest of every note but the service's replies) are what
        apply() later checks the thread against."""
        store = self.engine.store
        self.sync_reopened(row["repo"], row["number"], threads)
        tracked = store.threads(row["repo"], row["number"])
        watched = [t for t in tracked if t["status"] in WATCHED]
        found = self._locate(row["repo"], row["number"], watched, threads, me)
        own = []
        settled = [{"thread_id": t["thread_id"], "finding_id": t["finding_id"], "title": t["title"],
                    "status": t["status"]} for t in tracked if t["status"] in SETTLED]
        for item in watched:
            thread = found.get(item["marker"])
            if thread is None:
                continue
            if thread.resolved:
                settled.append({"thread_id": thread.id, "finding_id": item["finding_id"], "title": item["title"],
                                "status": "resolved_elsewhere"})
                continue
            own.append({
                "thread_id": thread.id, "finding_id": item["finding_id"], "title": item["title"],
                "file": item["file"], "line": item["line"], "score": item["score"], "status": item["status"],
                "newest_note_id": notes(thread, me)[-1].id, "version": digest(notes(thread, me)),
                "notes": [{"id": n.id, "author": n.author, "body": bundle.AGENT_PROMPT.sub("", n.body)}
                          for n in thread.notes],
            })
        return own, settled

    def settled_ids(self, repo_id: str, number: int) -> frozenset[str]:
        return frozenset(t["thread_id"] for t in self.engine.store.threads(repo_id, number, SETTLED) if t["thread_id"])

    def watching(self, row: dict) -> list[dict]:
        """Threads of the MR still open or disputed that this attempt did not post."""
        return [t for t in self.engine.store.threads(row["repo"], row["number"], WATCHED)
                if (t["review_id"], t["attempt"]) != (row["id"], row["attempt"])]

    # Applying a verdict

    def apply(self, row: dict, verdict: Verdict, threads: list[Thread], me: str, *, record_only: bool) -> Applied:
        """Act on each judgment whose thread is unchanged since the review read it: same tracked status (a decision
        sgiath made meanwhile wins) and same notes (a new or edited note is judged again by the next follow-up).
        fixed/answered -> reply once and resolve; open -> seen; disputed -> wait for sgiath with the proposed reply;
        each marks the other people's notes seen and drops what an earlier failed settlement intended. A failed
        settling write leaves the thread disputed for sgiath, remembering what was intended. `record_only` (dry run,
        or a verdict that reported injection or left files unread) stores the reasoning and writes nothing.

        Each judgment acts once: a thread records the attempt that judged it (`judged_by`), and a publish retry of
        that attempt only reports what it left, so a later decision of sgiath's stands. A skipped stale judgment bumps
        the thread's `skips`, which keys a new follow-up."""
        engine, store = self.engine, self.engine.store
        listed_path = engine.run_dir(row) / "mr/own_threads.json"
        listed = {t["thread_id"]: t for t in json.loads(listed_path.read_text())} if listed_path.exists() else {}
        current = {t.id: t for t in threads}
        forge = engine.forges[row["forge"]]
        attempt = f"{row['id']}:{row['attempt']}"
        result = Applied()
        if not record_only:
            watched = store.threads(row["repo"], row["number"], WATCHED)
            located = self._locate(row["repo"], row["number"], watched, threads, me)
            for item in watched:
                thread = located.get(item["marker"])
                if thread is not None and thread.resolved:
                    self._resolved(item, thread, me)
                    result.settled += 1
            self.sync_reopened(row["repo"], row["number"], threads)
        tracked = {t["thread_id"]: t for t in store.threads(row["repo"], row["number"]) if t["thread_id"]}
        for judgment in verdict.threads:
            item, read, thread = (tracked.get(judgment.thread_id), listed.get(judgment.thread_id),
                                  current.get(judgment.thread_id))
            if item is None or read is None:
                continue
            label = item["finding_id"]
            if item["judged_by"] == attempt:
                if item["status"] == "disputed":
                    result.disputed.append(f"{label}: {item['reasoning']}")
                elif item["status"] in SETTLED:
                    result.settled += 1
                continue
            if item["status"] not in WATCHED or thread is None or thread.resolved:
                continue
            version = digest(notes(thread, me))
            if item["status"] != read["status"] or version != read.get("version"):
                store.update_thread(row["repo"], row["number"], item["marker"], skips=item["skips"] + 1)
                engine.record("info", f"{label}: the thread changed since the review read it; judging it again later",
                              review_id=row["id"])
                continue

            def update(**fields):
                store.update_thread(row["repo"], row["number"], item["marker"], updated_at=self._now(),
                                    judged_by=attempt, **fields)

            if record_only:
                update(reasoning=judgment.reasoning, proposed_reply=judgment.reply or None)
                continue
            seen = digest([n for n in notes(thread, me) if n.author.casefold() != me.casefold()]) or None
            if judgment.status in ("fixed", "answered"):
                operation = f"{judgment.thread_id}:{version[:12]}"  # the same notes never get two replies
                store.update_thread(row["repo"], row["number"], item["marker"],
                                    pending=f"{judgment.status}@{version}")
                try:
                    if not replied(thread, operation, me):
                        forge.reply(row["path"], row["number"], judgment.thread_id,
                                    reply_body(me, judgment.reply, operation))
                    forge.resolve(row["path"], row["number"], judgment.thread_id)
                except ForgeError as error:
                    update(status="disputed", seen=seen, proposed_reply=None,
                           reasoning=f"Closing it as {judgment.status} failed ({error}). {judgment.reasoning}")
                    result.errors.append(f"{label}: {error}")
                    engine.record("warn", f"closing {label} as {judgment.status} failed: {error}", review_id=row["id"])
                    continue
                update(status=judgment.status, pending=None, seen=seen, proposed_reply=None,
                       reasoning=judgment.reasoning)
                result.settled += 1
                result.resolved.add(judgment.thread_id)
                engine.record("info", f"{label} {judgment.status}: replied and resolved", review_id=row["id"])
            elif judgment.status == "disputed":
                update(status="disputed", pending=None, seen=seen, proposed_reply=judgment.reply,
                       reasoning=judgment.reasoning)
                result.disputed.append(f"{label}: {judgment.reasoning}")
                engine.record("info", f"{label}: the reply needs your decision", review_id=row["id"])
            else:
                update(pending=None, seen=seen, reasoning=judgment.reasoning)
        return result

    def reconsider(self, repo_id: str, number: int) -> None:
        """After threads were settled: when the latest finished review is at the MR's current head, read every file,
        found no injection, and each of its findings reaching the threshold now sits in a settled or resolved thread,
        with no tracked thread of the MR still open or disputed: approve under `when_clean` if the MR is still ready
        under the repo's rules (draft, pipeline; the review request is not needed), else mark the MR reviewed
        (clears an earlier "requested changes" on GitLab). Writes wait out pause, dry run, quiet hours and a disabled
        repo; while they wait, or the MR waits for a draft, pipeline, other open threads, GitLab drafts or a failed
        write, the MR is rechecked every poll."""
        engine, store = self.engine, self.engine.store
        store.defer(repo_id, number)  # until a decision below; a failed read or write is retried on the next poll
        if store.has_pending_approval(repo_id, number):
            return
        settings = engine.settings()
        repo = settings["repos"].get(repo_id)
        if settings["dry_run"] or settings["paused"] or engine.quiet(engine.now())[0] or (repo and not repo["enabled"]):
            return
        candidate = self._settled_review(settings, repo_id, number)
        if candidate is None:
            self._undefer(repo_id, number)
            return
        row, settled_tracked, external_ids = candidate
        repo = repo_view(settings, repo_id)
        forge, me = engine.forges[row["forge"]], engine.me(row["forge"])
        change = forge.change(row["path"], row["number"], me)
        if moved(row, change):
            self._undefer(repo_id, number)
            return
        if repo["approval"] == "when_clean" and row["approved"]:
            self._undefer(repo_id, number)
            return
        if settled_tracked or external_ids:
            live = forge.threads(row["path"], row["number"])
            if self.sync_reopened(repo_id, number, live):
                self._undefer(repo_id, number)
                return
            resolved_ids = {t.id for t in live if t.resolved}
            if not external_ids.issubset(resolved_ids):
                self._wait_note(repo_id, number, row["id"], "not approving yet: waiting on other open review threads")
                return
        if repo["approval"] != "when_clean":
            if not self._can_write(settings, repo_id):
                return
            if skipped := forge.mark_reviewed(row["path"], change):
                self._wait_note(repo_id, number, row["id"], f"not marking reviewed yet: {skipped}")
                return
            self._undefer(repo_id, number)
            return
        ready = eligibility(replace(change, review_requested=True), repo["rules"], me)
        if ready.action != "review":
            if ready.action == "wait":
                self._wait_note(repo_id, number, row["id"], f"not approving yet: {ready.reason}")
                return
            self._undefer(repo_id, number)
            return
        if not self._can_write(settings, repo_id):
            return
        try:
            note = forge.approve(row["path"], change, on_unpinned=engine.unpinned_hook(row))
        except ApprovalStale as error:
            store.clear_pending_approval(repo_id, number)
            self._undefer(repo_id, number)
            engine.record("info", f"not approved: {error}", review_id=row["id"])
            return
        except ApprovalRetry as error:
            store.clear_pending_approval(repo_id, number)
            self._wait_note(repo_id, number, row["id"], f"not approving yet: {error}")
            return
        except ApprovalRevokeFailed as error:
            self._undefer(repo_id, number)
            if error.permanent:
                store.clear_pending_approval(repo_id, number)
            else:
                engine._revoke_notified.add((repo_id, number))
            engine.record("error", f"approval revoke failed: {error}", review_id=row["id"])
            engine.notify(f"Approval revoke failed: {bundle.ref(row['forge'], row['path'], row['number'])}", str(error))
            return
        store.mark_approved(row["id"], row["attempt"], repo_id, number)
        self._undefer(repo_id, number)
        suffix = f" ({note})" if note else ""
        engine.record("info", f"approved at @{row['head_sha'][:8]}: every comment is settled{suffix}",
                      review_id=row["id"])

    def _undefer(self, repo_id: str, number: int) -> None:
        self._wait_logged.pop((repo_id, number), None)
        self.engine.store.undefer(repo_id, number)

    def _wait_note(self, repo_id: str, number: int, review_id: int, message: str) -> None:
        if self._wait_logged.get((repo_id, number)) != message:
            self._wait_logged[(repo_id, number)] = message
            self.engine.record("info", message, review_id=review_id)

    def _can_write(self, settings: dict, repo_id: str) -> bool:
        """Recheck mutable UI settings right before a forge write, just like Publisher._changed."""
        current = self.engine.settings()
        if current["paused"] or current["dry_run"] or self.engine.quiet(self.engine.now())[0]:
            return False
        repo = current["repos"].get(repo_id)
        if not repo or not repo["enabled"]:
            return False
        return repo["approval"] == settings["repos"][repo_id]["approval"]

    def sync_reopened(self, repo_id: str, number: int, threads: list[Thread]) -> bool:
        """Reopen any locally settled tracked thread that is unresolved on the forge; True when any reopened."""
        by_id = {t.id: t for t in threads}
        reopened = [t for t in self.engine.store.threads(repo_id, number, SETTLED)
                    if t["thread_id"] in by_id and not by_id[t["thread_id"]].resolved]
        for item in reopened:
            self._reopened(item)
        return bool(reopened)

    def _reopened(self, item: dict) -> None:
        self.engine.store.update_thread(item["repo"], item["number"], item["marker"], status="open", pending=None,
                                        proposed_reply=None, updated_at=self._now())
        self.engine.record("info", f"{item['finding_id']} of review {item['review_id']} was reopened on the forge;"
                                   " watching again", review_id=item["review_id"])

    def _settled_review(self, settings: dict, repo_id: str, number: int) -> tuple[dict, list[dict], set[str]] | None:
        """The MR's latest finished review, its settled tracked threads and any external thread ids (`already_open` /
        `already_resolved` findings not tracked by sgiath) that must be resolved on the forge, when the review read
        everything, found no injection (nor did a later follow-up on the same head), and has no open/disputed tracked
        threads or other blocking findings at the current threshold."""
        store = self.engine.store
        if repo_id not in settings["repos"]:
            return None
        threshold = repo_view(settings, repo_id)["threshold"]
        all_rows = store.for_mr(repo_id, number)
        reviews = [r for r in all_rows if r["kind"] == "review" and r["status"] == "done"]
        if not reviews or store.threads(repo_id, number, WATCHED):
            return None
        row = reviews[-1]
        if row["dry_run"] or row["not_reviewed"] or row["injection_attempts"]:
            return None
        row_order = (row["finished_at"] or "", row["id"])
        if any(
            r["kind"] == "follow_up" and r["status"] == "done" and r["head_sha"] == row["head_sha"]
            and (r["finished_at"] or "", r["id"]) > row_order
            and (r["injection_attempts"] or r["not_reviewed"])
            for r in all_rows
        ):
            return None
        tracked = store.threads(repo_id, number, SETTLED)
        settled_threads = {t["thread_id"] for t in tracked if t["thread_id"]}
        settled_findings = {(t["review_id"], t["attempt"], t["finding_id"]) for t in tracked}
        external_ids: set[str] = set()
        for finding in store.findings(row["id"], row["attempt"]):
            state = finding["state"]
            if state == "settled" or finding["score"] < threshold:
                continue  # judged by the current threshold, which may have changed since the review
            if state == "posted" and (row["id"], row["attempt"], finding["finding_id"]) in settled_findings:
                continue
            if state in ("already_open", "already_resolved") and finding["existing_thread_id"]:
                if finding["existing_thread_id"] not in settled_threads:
                    external_ids.add(finding["existing_thread_id"])
                continue
            return None
        return row, tracked, external_ids

    # sgiath's decisions on a disputed thread (explicit actions: like Post anyway they write even in dry run)

    def accept(self, key: tuple, reply: str | None) -> None:
        """Accept the author's answer: reply if text is given (once), resolve, and count the thread as fixed."""
        item, forge, thread = self._disputed(key, write=True)
        if thread:  # a resolve whose answer is lost still counts, while the notes are those sgiath accepted
            self.engine.store.update_thread(*key, pending=f"accepted@{digest(notes(thread, self._me(item)))}")
        if reply and reply.strip():
            operation = f"{item['thread_id']}:accept:{(item['seen'] or '')[:12]}"
            if not replied(thread, operation, self._me(item)):
                forge.reply(item["path"], item["number"], item["thread_id"],
                            f"{reply.strip()}\n\n{reply_marker(operation)}")
        forge.resolve(item["path"], item["number"], item["thread_id"])
        self.engine.store.update_thread(*key, status="accepted", pending=None, proposed_reply=None,
                                        updated_at=self._now())
        self.engine.record("info", f"{item['finding_id']}: answer accepted and resolved", review_id=item["review_id"])
        self.reconsider(item["repo"], item["number"])

    def reply(self, key: tuple, body: str) -> None:
        """Post sgiath's reply; the thread stays open and is watched again."""
        from .engine import ActionError

        if not body or not body.strip():
            raise ActionError("the reply is empty")
        item, forge, _ = self._disputed(key, write=True)
        forge.reply(item["path"], item["number"], item["thread_id"], body.strip())
        self.engine.store.update_thread(*key, status="open", pending=None, proposed_reply=None,
                                        updated_at=self._now())
        self.engine.record("info", f"{item['finding_id']}: replied, still open", review_id=item["review_id"])

    def dismiss(self, key: tuple) -> None:
        """Keep the thread open without writing anything."""
        item, _, _ = self._disputed(key, write=False)
        self.engine.store.update_thread(*key, status="open", pending=None, proposed_reply=None,
                                        updated_at=self._now())
        self.engine.record("info", f"{item['finding_id']}: kept open", review_id=item["review_id"])

    # Helpers

    def _disputed(self, key: tuple, *, write: bool) -> tuple[dict, object, Thread | None]:
        from .engine import ActionError

        item = self.engine.store.thread(*key)
        settings = self.engine.settings()
        if item is None or item["repo"] not in settings["repos"]:
            raise ActionError("no such thread")
        if item["status"] != "disputed":
            raise ActionError(f"thread is {item['status']}")
        if not write:
            return item, None, None
        if settings["paused"]:
            raise ActionError("paused")
        if not item["thread_id"]:
            raise ActionError("the thread is not located on the forge yet")
        forge = self.engine.forges[item["forge"]]
        thread = next((t for t in forge.threads(item["path"], item["number"]) if t.id == item["thread_id"]), None)
        return item, forge, thread

    def _locate(self, repo_id: str, number: int, tracked: list[dict], threads: list[Thread], me: str) -> dict:
        """marker -> forge thread; a thread id first found by its marker is saved."""
        by_id = {t.id: t for t in threads}
        markers = None
        found = {}
        for item in tracked:
            thread_id = item["thread_id"]
            if not thread_id:
                markers = own_markers(threads, me) if markers is None else markers
                thread_id = markers.get(item["marker"], (None, None))[0]
                if thread_id:
                    self.engine.store.update_thread(repo_id, number, item["marker"], thread_id=thread_id)
            if thread_id in by_id:
                found[item["marker"]] = by_id[thread_id]
        return found

    def _me(self, item: dict) -> str:
        return self.engine.me(item["forge"])

    def _now(self) -> str:
        return self.engine.now().astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def notes(thread: Thread, me: str) -> list[Note]:
    """The thread's notes but the service's own replies (by `me`, ending in a reply marker); never empty."""
    found = [n for n in thread.notes if not (n.author.casefold() == me.casefold() and REPLY_END.search(n.body))]
    return found or list(thread.notes[:1])


def digest(items: list[Note], *extra: str) -> str:
    """Names `items` by id, author and body (and `extra`); "" for none."""
    if not items:
        return ""
    data = json.dumps([[n.id, n.author, n.body] for n in items] + list(extra), ensure_ascii=False)
    return hashlib.sha256(data.encode()).hexdigest()[:16]


def replied(thread: Thread | None, operation: str, me: str) -> bool:
    """Whether the reply of `operation` is already in the thread (its answer may have been lost)."""
    mark = reply_marker(operation)
    return bool(thread) and any(n.author.casefold() == me.casefold() and mark in n.body for n in thread.notes)


def write(run_dir: Path, own: list[dict], settled: list[dict]) -> None:
    (run_dir / "mr/own_threads.json").write_text(json.dumps(own, indent=2, ensure_ascii=False) + "\n")
    (run_dir / "mr/settled_threads.json").write_text(json.dumps(settled, indent=2, ensure_ascii=False) + "\n")
