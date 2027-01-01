"""List SQLite candidates and exclude linked Git worktrees from both backup passes."""

import json
import os
import re
import stat
import sys


def fail(error):
    raise error


def is_worktree(directory):
    marker = os.path.join(directory, ".git")
    if not stat.S_ISREG(os.lstat(marker).st_mode):
        return False
    # Git submodules also use gitfiles, but point into modules/ instead.
    with open(marker, "rb") as f:
        return re.fullmatch(rb"gitdir: .*/worktrees/[^/\r\n]+", f.readline(4096).rstrip(b"\r\n")) is not None


def restic_pattern(path):
    # Restic expands environment variables and globs in line-based exclude files.
    if "\n" in path or "\r" in path:
        raise ValueError(f"Cannot represent worktree in restic exclude file: {path!r}")
    pattern = re.sub(r"([\\*?\[])", r"\\\1", path).replace("$", "[$]")
    return pattern[:-1] + f"[{pattern[-1]}]" if pattern[-1].isspace() else pattern


with open(sys.argv[1]) as f:
    config = json.load(f)
skip_names = set(config["skipNames"])
skip_paths = set(config["skipPaths"])

with open(config["worktrees"], "w") as excludes:
    for root in config["roots"]:
        device = os.stat(root).st_dev
        for directory, dirs, files in os.walk(root, onerror=fail):
            if ".git" in files and is_worktree(directory):
                print(restic_pattern(directory), file=excludes)
                dirs.clear()
                continue
            dirs[:] = [
                name for name in dirs
                if name not in skip_names
                and (path := os.path.join(directory, name)) not in skip_paths
                and os.lstat(path).st_dev == device
            ]
            for name in files:
                if name.endswith((".db", ".sqlite", ".sqlite3")):
                    path = os.path.join(directory, name)
                    info = os.lstat(path)
                    if stat.S_ISREG(info.st_mode) and info.st_size:
                        sys.stdout.buffer.write(os.fsencode(path) + b"\0")
