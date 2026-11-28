"""GitLab through `glab api`, with glab's own login."""

import json
import re
import tempfile
from urllib.parse import quote, urlencode

from ..models import Change, Comment, FileDiff, Note, Posted, Thread
from ..proc import CommandError, concat_pages, run
from .base import ApprovalRetry, ApprovalRevokeFailed, ApprovalStale, ForgeError

FAILED_PIPELINES = {"failed", "canceled"}
HTTP_401 = re.compile(r"\(HTTP 401\)|:\s*401\b")
HTTP_404 = re.compile(r"\(HTTP 404\)|:\s*404\b")
HTTP_409 = re.compile(r"\(HTTP 409\)|:\s*409\b")
DEFINITE_REJECT = re.compile(r"\(HTTP (?:400|401|403|404|405|409|422)\)|:\s*(?:400|401|403|404|405|409|422)\b")


class GitLab:
    name = "gitlab"

    def whoami(self) -> str:
        return self._get("user")["username"]

    def candidates(self, path: str, me: str, include_authors: list[str]) -> list[int]:
        queries = [{"reviewer_username": me}] + [{"author_username": author} for author in include_authors]
        found: list[int] = []
        for query in queries:
            for item in self._get_all(f"{_project(path)}/merge_requests", {"state": "opened", **query}):
                if item["iid"] not in found:
                    found.append(item["iid"])
        return found

    def change(self, path: str, number: int, me: str) -> Change:
        mr = self._get(f"{_project(path)}/merge_requests/{number}")
        refs = mr.get("diff_refs") or {}
        reviewers = tuple(r["username"] for r in mr.get("reviewers", []))
        return Change(
            repo=f"gitlab:{path}",
            number=mr["iid"],
            title=mr["title"],
            url=mr["web_url"],
            author=mr["author"]["username"],
            state=mr["state"],
            draft=bool(mr.get("draft")),
            labels=tuple(mr.get("labels", [])),
            head_sha=mr["sha"],
            base_sha=refs.get("base_sha") or "",
            target=mr["target_branch"],
            pipeline=_pipeline((mr.get("head_pipeline") or {}).get("status")),
            reviewers=reviewers,
            review_requested=me.lower() in {r.lower() for r in reviewers},
            diff_refs=refs,
            description=mr.get("description") or "",
        )

    def diffs(self, path: str, change: Change) -> list[FileDiff]:
        return [
            FileDiff(
                old_path=d["old_path"],
                new_path=d["new_path"],
                patch=d.get("diff") or "",
                truncated=bool(d.get("too_large") or d.get("collapsed")),
            )
            for d in self._get_all(f"{_project(path)}/merge_requests/{change.number}/diffs")
        ]

    def threads(self, path: str, number: int) -> list[Thread]:
        threads = []
        for discussion in self._get_all(f"{_project(path)}/merge_requests/{number}/discussions"):
            notes = [n for n in discussion.get("notes", []) if not n.get("system")]
            if not notes:
                continue
            resolvable = [n for n in notes if n.get("resolvable")]
            position = notes[0].get("position") or {}
            threads.append(
                Thread(
                    id=discussion["id"],
                    resolved=bool(resolvable) and all(n.get("resolved") for n in resolvable),
                    notes=tuple(Note(n["author"]["username"], n.get("body") or "", str(n["id"])) for n in notes),
                    path=position.get("new_path") or position.get("old_path"),
                    line=position.get("new_line") or position.get("old_line"),
                )
            )
        return threads

    def post(self, path: str, change: Change, comments: list[Comment]) -> list[Posted]:
        posted = []
        for comment in comments:
            payload = {"body": comment.body, "position": _position(change, comment)}
            try:
                created = json.loads(self._post(f"{_project(path)}/merge_requests/{change.number}/discussions", payload))
            except (CommandError, ValueError) as error:
                raise ForgeError(f"posting {comment.finding_id} on {change.url}: {error}") from error
            note_id = created["notes"][0]["id"]
            posted.append(Posted(comment.finding_id, created["id"], f"{change.url}#note_{note_id}"))
        return posted

    def mark_reviewed(self, path: str, change: Change) -> str | None:
        return None if self._set_state(path, change, "reviewed") else "you have unpublished drafts"

    def request_changes(self, path: str, change: Change) -> str | None:
        return None if self._set_state(path, change, "requested_changes") else "you have unpublished drafts"

    def _set_state(self, path: str, change: Change, state: str) -> bool:
        """Publishing with no drafts only sets the state; with drafts pending it would publish sgiath's drafts too, so
        it is skipped (False)."""
        base = f"{_project(path)}/merge_requests/{change.number}"
        if self._get_all(f"{base}/draft_notes"):
            return False
        try:
            self._post(f"{base}/draft_notes/bulk_publish", {"reviewer_state": state})
        except CommandError as error:
            raise ForgeError(f"setting {change.url} to {state}: {error}") from error
        return True

    def approve(self, path: str, change: Change, *, on_unpinned=None) -> str | None:
        approvals = self._get(f"{_project(path)}/merge_requests/{change.number}/approvals")
        me = self.whoami()
        if _approved_by(approvals, me):
            return None
        endpoint = f"{_project(path)}/merge_requests/{change.number}/approve"
        try:
            self._post(endpoint, {"sha": change.head_sha})
            return None
        except CommandError as error:
            if _is_head_mismatch(error):
                raise ApprovalStale(f"head moved before approval ({change.url} @{change.head_sha[:8]})") from error
            if _is_diff_changed(error):
                return self._approve_unpinned(path, change, me, on_unpinned)
            self._classify_401(path, change, error)
            raise ForgeError(f"approving {change.url} at {change.head_sha[:8]}: {error}") from error

    def reconcile_unpinned_approval(self, pending: dict, *, on_revoke=None) -> tuple[str, str]:
        path, number = pending["path"], pending["number"]
        approvals = self._get(f"{_project(path)}/merge_requests/{number}/approvals")
        me = self.whoami()
        if not _approved_by(approvals, me):
            return "absent", ""
        if pending.get("must_revoke"):
            reason = pending.get("revoke_reason") or "prior verification failed"
            self._revoke(path, number, pending["url"], me, reason)
            return "revoked", reason
        expected = (pending["head_sha"], pending["base_sha"], pending["start_sha"], pending["target"])
        try:
            kind, reason, mr = self._verify_live_diff(path, number, expected)
        except ForgeError as error:
            reason = f"could not verify live diff ({error})"
            if on_revoke is not None:
                on_revoke(reason)
            self._revoke(path, number, pending["url"], me, reason)
            return "revoked", reason
        if kind == "ok":
            return "verified", ""
        if kind == "locked":
            return "pending", reason
        if on_revoke is not None:
            on_revoke(reason)
        self._revoke(path, number, pending["url"], me, reason, mr_state=mr.get("state") or "")
        return "revoked", reason

    def _approve_unpinned(self, path: str, change: Change, me: str, on_unpinned) -> str:
        # GitLab's POST /approve?sha=<head> rejects with 409 whenever an older MR diff version shared the same
        # head SHA with a different patch ID (e.g. a stacked MR whose target branch updated), even after reviewing
        # the current diff, because /approve accepts only `sha` and no base/patch/diff id
        # (gitlab-org/gitlab app/models/merge_request.rb#diff_changed_since_head?).
        # Remove this fallback once GitLab accepts a diff/patch identifier on /approve.
        expected = _diff_identity(change)
        if expected is None:
            raise ForgeError(
                f"approving {change.url} at {change.head_sha[:8]}: GitLab refused --sha and diff_refs are incomplete"
            )
        kind, reason, _ = self._verify_live_diff(path, change.number, expected)
        if kind == "stale":
            raise ApprovalStale(reason)
        if kind in ("retry", "locked"):
            raise ApprovalRetry(reason)
        if on_unpinned is not None:
            on_unpinned("pending", change)
        try:
            self._post(f"{_project(path)}/merge_requests/{change.number}/approve", {})
        except CommandError as error:
            if _is_definite_reject(error) and on_unpinned is not None:
                on_unpinned("clear", None)
            self._classify_401(path, change, error)
            raise ForgeError(f"approving {change.url} without --sha: {error}") from error
        try:
            kind, reason, mr = self._verify_live_diff(path, change.number, expected)
        except ForgeError as error:
            reason = f"could not re-read MR after unpinned approval: {error}"
            if on_unpinned is not None:
                on_unpinned("revoke", reason)
            self._revoke(path, change.number, change.url, me, reason)
            if on_unpinned is not None:
                on_unpinned("clear", None)
            raise ForgeError(
                f"approving {change.url}: could not verify MR after unpinned approval ({error}); approval revoked"
            ) from error
        if kind == "ok":
            return "without --sha after confirming current diff"
        if kind == "locked":
            raise ForgeError(f"approving {change.url}: {reason}; keeping approval pending to verify once unlocked")
        if on_unpinned is not None:
            on_unpinned("revoke", reason)
        self._revoke(path, change.number, change.url, me, reason, mr_state=mr.get("state") or "")
        if on_unpinned is not None:
            on_unpinned("clear", None)
        if kind == "stale":
            raise ApprovalStale(f"{reason}; unpinned approval revoked")
        raise ApprovalRetry(f"{reason}; unpinned approval revoked")

    def _classify_401(self, path: str, change: Change, error: CommandError) -> None:
        """GitLab answers 401 from POST /approve when the MR merged in flight. Re-read the MR so a merged/moved MR
        finishes cleanly without masking real auth failures."""
        if not HTTP_401.search(" ".join(str(error).split())):
            return
        try:
            mr = self._get(f"{_project(path)}/merge_requests/{change.number}")
        except ForgeError:
            return
        state = mr.get("state") or ""
        if state == "locked":
            raise ApprovalRetry("the change is locked for merge") from error
        if state != "opened":
            raise ApprovalStale(f"the change is {state}") from error
        refs = mr.get("diff_refs") or {}
        if (mr.get("sha") or "") != change.head_sha:
            raise ApprovalStale(f"head moved to {(mr.get('sha') or '')[:8]}") from error
        if change.base_sha and (refs.get("base_sha") or "") != change.base_sha:
            raise ApprovalStale(f"base moved to {(refs.get('base_sha') or '')[:8]}") from error
        if (mr.get("target_branch") or "") != change.target:
            raise ApprovalStale(f"retargeted to {mr.get('target_branch') or ''}") from error

    def _verify_live_diff(
        self, path: str, number: int, expected: tuple[str, str, str, str]
    ) -> tuple[str, str, dict]:
        """Verify both GitLab's persisted MR diff and the live source/target git refs (catching pushes whose
        asynchronous diff update has not finished yet)."""
        mr = self._get(f"{_project(path)}/merge_requests/{number}")
        kind, reason = _compare_mr(expected, mr)
        if kind != "ok":
            return kind, reason, mr
        exp_head, exp_base, _, exp_target = expected
        source_project = mr.get("source_project_id")
        source_branch = mr.get("source_branch") or ""
        target_project = mr.get("target_project_id") or mr.get("project_id")
        if not (source_project and source_branch and target_project):
            raise ForgeError(f"MR {path}!{number} is missing branch or project metadata to verify live refs")
        try:
            source_ref = self._get(f"projects/{source_project}/repository/branches/{quote(source_branch, safe='')}")
        except ForgeError as error:
            if HTTP_404.search(str(error)):
                return "stale", f"source branch {source_branch} no longer exists", mr
            raise
        source_tip = (source_ref.get("commit") or {}).get("id") or ""
        if source_tip != exp_head:
            return "stale", f"source branch moved to {source_tip[:8] or 'missing'}", mr
        try:
            target_ref = self._get(f"projects/{target_project}/repository/branches/{quote(exp_target, safe='')}")
        except ForgeError as error:
            if HTTP_404.search(str(error)):
                return "stale", f"target branch {exp_target} no longer exists", mr
            raise
        target_tip = (target_ref.get("commit") or {}).get("id") or ""
        if not target_tip:
            raise ForgeError(f"target branch {exp_target} of {path}!{number} has no commit id")
        mb = self._get(f"projects/{target_project}/repository/merge_base", [("refs[]", target_tip), ("refs[]", exp_head)])
        live_base = mb.get("id") or ""
        if live_base != exp_base:
            return "stale", f"live merge base moved to {live_base[:8] or 'missing'}", mr
        mr = self._get(f"{_project(path)}/merge_requests/{number}")
        kind, reason = _compare_mr(expected, mr)
        if kind != "ok":
            return kind, reason, mr
        if (
            mr.get("source_project_id") != source_project
            or (mr.get("source_branch") or "") != source_branch
            or (mr.get("target_project_id") or mr.get("project_id")) != target_project
        ):
            return "stale", "MR branch metadata changed during verification", mr
        return "ok", "", mr

    def _revoke(self, path: str, number: int, url: str, me: str, reason: str, *, mr_state: str = "") -> None:
        # Call REST /unapprove directly: `glab mr revoke` rejects closed MRs client-side before sending the request.
        try:
            self._post(f"{_project(path)}/merge_requests/{number}/unapprove", {})
            return
        except CommandError as revoke_error:
            # GitLab returns 404 from POST /unapprove when the approval is already gone
            # (e.g. reset_approvals_on_push already cleared it on the push that moved the MR).
            try:
                approvals = self._get(f"{_project(path)}/merge_requests/{number}/approvals")
            except ForgeError as check_error:
                raise ApprovalRevokeFailed(
                    f"{url} changed during unpinned approval ({reason});"
                    f" revoking failed ({revoke_error}) and approval state could not be checked ({check_error})"
                ) from revoke_error
            if not _approved_by(approvals, me):
                return
            if not mr_state:
                try:
                    mr_state = self._get(f"{_project(path)}/merge_requests/{number}").get("state") or ""
                except ForgeError:
                    mr_state = ""
            raise ApprovalRevokeFailed(
                f"{url} changed during unpinned approval ({reason}),"
                f" and revoking the approval failed: {revoke_error}",
                permanent=mr_state == "merged",
            ) from revoke_error

    def reply(self, path: str, number: int, thread_id: str, body: str) -> Posted:
        base = f"{_project(path)}/merge_requests/{number}/discussions/{thread_id}"
        try:
            created = json.loads(self._post(f"{base}/notes", {"body": body}))
        except (CommandError, ValueError) as error:
            raise ForgeError(f"replying in discussion {thread_id} of {path}!{number}: {error}") from error
        return Posted("", str(created["id"]), "")

    def resolve(self, path: str, number: int, thread_id: str) -> None:
        base = f"{_project(path)}/merge_requests/{number}/discussions/{thread_id}"
        try:
            self._post(base, {"resolved": True}, method="PUT")
        except CommandError as error:
            raise ForgeError(f"resolving discussion {thread_id} of {path}!{number}: {error}") from error

    def discovered(self, me: str) -> list[dict]:
        items = self._get_all("merge_requests", {"scope": "all", "state": "opened", "reviewer_username": me})
        return [
            {
                "forge": self.name,
                "path": item["references"]["full"].rsplit("!", 1)[0],
                "number": item["iid"],
                "title": item["title"],
                "url": item["web_url"],
            }
            for item in items
        ]

    def _get(self, path: str, params: dict | None = None):
        try:
            return json.loads(run(["glab", "api", _url(path, params)], timeout=60))
        except (CommandError, ValueError) as error:
            raise ForgeError(f"GET {path}: {error}") from error

    def _get_all(self, path: str, params: dict | None = None) -> list:
        try:
            out = run(["glab", "api", "--paginate", _url(path, {"per_page": 100, **(params or {})})], timeout=180)
            return concat_pages(out)
        except (CommandError, ValueError) as error:
            raise ForgeError(f"GET {path}: {error}") from error

    @staticmethod
    def _post(path: str, payload: dict, method: str = "POST") -> str:
        with tempfile.NamedTemporaryFile("w", suffix=".json") as handle:
            json.dump(payload, handle)
            handle.flush()
            cmd = ["glab", "api", "--method", method, path, "--header", "Content-Type: application/json"]
            return run([*cmd, "--input", handle.name], timeout=60)


def _project(path: str) -> str:
    return f"projects/{quote(path, safe='')}"


def _url(path: str, params: dict | None) -> str:
    return f"{path}?{urlencode(params, quote_via=quote)}" if params else path


def _pipeline(status: str | None) -> str:
    if status is None:
        return "none"
    if status == "success":
        return "success"
    if status in FAILED_PIPELINES:
        return "failed"
    return "running"


def _position(change: Change, comment: Comment) -> dict:
    refs = change.diff_refs
    anchor = comment.anchor
    data = {
        "position_type": "text",
        "base_sha": refs["base_sha"],
        "start_sha": refs["start_sha"],
        "head_sha": refs["head_sha"],
        "old_path": anchor.old_path,
        "new_path": anchor.new_path,
        "old_line": anchor.old_line,
        "new_line": anchor.new_line,
    }
    return {k: v for k, v in data.items() if v is not None}


def _approved_by(approvals: dict, me: str) -> bool:
    return me.casefold() in {a["user"]["username"].casefold() for a in approvals.get("approved_by", [])}


def _is_diff_changed(error: CommandError) -> bool:
    text = " ".join(str(error).split())
    return bool(HTTP_409.search(text)) and "Merge request diff changed since a version with this SHA" in text


def _is_head_mismatch(error: CommandError) -> bool:
    text = " ".join(str(error).split())
    return bool(HTTP_409.search(text)) and "SHA does not match HEAD of source branch" in text


def _is_definite_reject(error: CommandError) -> bool:
    return bool(DEFINITE_REJECT.search(" ".join(str(error).split())))


def _diff_identity(change: Change) -> tuple[str, str, str, str] | None:
    refs = change.diff_refs or {}
    head, base, start = refs.get("head_sha") or "", refs.get("base_sha") or "", refs.get("start_sha") or ""
    if not (change.head_sha and change.base_sha and change.target and head and base and start):
        return None
    if head != change.head_sha or base != change.base_sha:
        return None
    return (change.head_sha, change.base_sha, start, change.target)


def _compare_mr(expected: tuple[str, str, str, str], mr: dict) -> tuple[str, str]:
    exp_head, exp_base, exp_start, exp_target = expected
    refs = mr.get("diff_refs") or {}
    sha = mr.get("sha") or ""
    target = mr.get("target_branch") or ""
    state = mr.get("state") or ""
    act_head, act_base, act_start = refs.get("head_sha") or "", refs.get("base_sha") or "", refs.get("start_sha") or ""
    if sha != exp_head:
        return "stale", f"head moved to {sha[:8] or 'missing'}"
    if act_base != exp_base:
        return "stale", f"base moved to {act_base[:8] or 'missing'}"
    if target != exp_target:
        return "stale", f"retargeted to {target}"
    if act_head != exp_head:
        return "stale", f"diff head moved to {act_head[:8] or 'missing'}"
    if state != "opened":
        if state == "locked":
            return "locked", "the change is locked for merge"
        return "stale", f"the change is {state}"
    if mr.get("detailed_merge_status") == "preparing" or mr.get("merge_status") == "preparing":
        return "retry", "MR diff is still preparing"
    if act_start != exp_start:
        return "retry", f"target tip moved to {act_start[:8] or 'missing'}"
    return "ok", ""
