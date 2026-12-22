"""auto-review: review changes that request your review, in T3 threads, with a local web UI."""

import argparse
import fcntl
import html
import logging
import os
import signal
import subprocess
import sys
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from . import checkout
from .engine import Engine
from .forge.github import GitHub
from .forge.gitlab import GitLab
from .server import App
from .settings import SettingsFile
from .store import Store
from .t3 import T3Client

log = logging.getLogger("auto-review")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="auto-review", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="run the poller and the web UI")
    serve.add_argument("--defaults", type=Path, required=True, help="settings defaults (JSON, from Nix)")
    serve.add_argument("--port", type=int, default=8787)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stdout)

    state = state_dir()
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = open(state / "lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print(f"auto-review: another auto-review holds {state / 'lock'}", file=sys.stderr)
        return 1
    store = Store(state / "state.db")
    return _serve(store, state, args)


def state_dir() -> Path:
    if directory := os.environ.get("STATE_DIRECTORY"):
        return Path(directory.split(":")[0])
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "auto-review"


def _serve(store: Store, state: Path, args) -> int:
    settings = SettingsFile(args.defaults, state / "overrides.json")
    t3 = T3Client()
    engine = Engine(
        store, settings.get, {"gitlab": GitLab(), "github": GitHub()}, t3, checkout.fetch, state / "runs",
        Notifier(settings.get), lambda: datetime.now(UTC),
    )
    current = settings.get()
    mode = "paused" if current["paused"] else "dry run" if current["dry_run"] else "live"
    enabled = [repo_id for repo_id, repo in current["repos"].items() if repo["enabled"]]
    log.info("started (%s): watching %s", mode, ", ".join(enabled) or "no repos")
    signal.signal(signal.SIGTERM, _interrupt)
    try:
        App(engine, store, settings, t3, args.port).serve()
    except KeyboardInterrupt:
        log.info("stopping")
    finally:
        t3.close()
    return 0


def _interrupt(*_) -> None:
    raise KeyboardInterrupt


class Notifier:
    """Desktop notification and, when set, an ntfy topic. Failures to notify are logged, never raised."""

    def __init__(self, settings):
        self.settings = settings

    def __call__(self, title: str, body: str) -> None:
        notify = self.settings()["notify"]
        if notify["desktop"]:
            try:
                subprocess.run(
                    ["busctl", "--user", "call", "--", "org.freedesktop.Notifications",
                     "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "Notify", "susssasa{sv}i",
                     "auto-review", "0", "", title, html.escape(body[:500], quote=False), "0", "0", "-1"],
                    capture_output=True, timeout=10,
                )
            except (OSError, subprocess.TimeoutExpired) as error:
                log.warning("desktop notification failed: %s", error)
        if notify["ntfy_url"]:
            request = urllib.request.Request(notify["ntfy_url"], data=body[:2000].encode(), method="POST",
                                             headers={"Title": title.encode("ascii", "replace").decode()})
            try:
                urllib.request.urlopen(request, timeout=30).close()
            except OSError as error:
                log.warning("ntfy notification failed: %s", error)
