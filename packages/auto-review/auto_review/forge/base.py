"""The interface each forge implements. Every write is pinned to the reviewed head where the forge allows it."""

from collections.abc import Callable
from typing import Protocol

from ..models import Change, Comment, FileDiff, Posted, Thread


class ForgeError(Exception):
    pass


class IncompleteSearch(ForgeError):
    """The forge answered but could not list every review request."""


class ApprovalStale(ForgeError):
    """The MR/PR moved (closed, new head/base or retargeted) before or while approving; it is not approved."""


class ApprovalRetry(ForgeError):
    """The MR diff was preparing or `start_sha` drifted while approving without `--sha`; any approval was revoked."""


class ApprovalRevokeFailed(ForgeError):
    """An unpinned approval could not be verified or revoked after the MR changed; manual check needed."""

    def __init__(self, message: str, *, permanent: bool = False):
        super().__init__(message)
        self.permanent = permanent


class Forge(Protocol):
    name: str

    def whoami(self) -> str:
        """The authenticated username."""

    def candidates(self, path: str, me: str, include_authors: list[str]) -> list[int]:
        """Numbers of open MRs in `path` that request review from `me`, plus open MRs by `include_authors`."""

    def change(self, path: str, number: int, me: str) -> Change:
        """The MR now; `review_requested` says whether `me` is still a requested reviewer."""

    def diffs(self, path: str, change: Change) -> list[FileDiff]:
        """The diff between `change.base_sha` and `change.head_sha` as the forge shows it."""

    def threads(self, path: str, number: int) -> list[Thread]:
        """Every review discussion with its notes."""

    def post(self, path: str, change: Change, comments: list[Comment]) -> list[Posted]:
        """Post each comment on its diff line at `change.head_sha`. GitLab: one discussion each; GitHub: one review
        comment each (a COMMENT review would need a top-level body). Never posts a comment without a position."""

    def mark_reviewed(self, path: str, change: Change) -> str | None:
        """GitLab: set `me`'s reviewer state to "left comments" unless `me` has unpublished drafts. GitHub: nothing.
        None when the state was set (or not applicable), else why it was skipped."""

    def request_changes(self, path: str, change: Change) -> str | None:
        """GitLab: set `me`'s reviewer state to "requested changes", with the same drafts guard. GitHub: nothing (a
        REQUEST_CHANGES review needs a top-level body). None when the state was set, else why it was not."""

    def reply(self, path: str, number: int, thread_id: str, body: str) -> Posted:
        """Reply in the thread `thread_id` (GitLab discussion id, GitHub review-thread node id)."""

    def resolve(self, path: str, number: int, thread_id: str) -> None:
        """Mark the thread resolved."""

    def approve(
        self, path: str, change: Change, *, on_unpinned: Callable[[str, object], None] | None = None
    ) -> str | None:
        """Approve as `me`, pinned to `change.head_sha` (or unpinned after confirming `change`'s reviewed diff and
        live branch refs when GitLab refuses `--sha` over an older diff version with the same head); nothing when
        `me` already approved. `on_unpinned` records lifecycle transitions for unpinned writes (`"pending"`,
        `"revoke"`, `"clear"`). Returns an optional event note."""

    def reconcile_unpinned_approval(
        self, pending: dict, *, on_revoke: Callable[[str], None] | None = None
    ) -> tuple[str, str]:
        """Reconcile an unpinned approval left pending by a timeout, crash, merge lock or failed revoke: returns
        `("absent", "")`, `("pending", reason)`, `("verified", "")`, or `("revoked", reason)`."""

    def discovered(self, me: str) -> list[dict]:
        """Open review requests for `me` anywhere: {"forge", "path", "number", "title", "url"}."""
