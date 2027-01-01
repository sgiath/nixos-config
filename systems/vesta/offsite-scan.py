"""List SQLite candidates and exclude linked Git worktrees from both backup passes."""

import json
import os
import re
import stat
import sys
from contextlib import suppress


def is_worktree(directory):
    marker = os.path.join(directory, ".git")
    if not stat.S_ISREG(os.lstat(marker).st_mode):
        return False
    with open(marker, "rb") as f:
        match = re.fullmatch(rb"gitdir: (.*/worktrees/[^/\r\n]+)", f.readline(4096).rstrip(b"\r\n"))
    if not match:
        return False
    # Git submodules can also be named worktrees/<name>, but only a linked
    # worktree's admin directory has a commondir file. Keep orphaned trees excluded.
    admin = os.path.join(directory, os.fsdecode(match[1]))
    return not os.path.isdir(admin) or os.path.isfile(os.path.join(admin, "commondir"))


def restic_pattern(path):
    # Restic expands environment variables and globs in line-based exclude files.
    if "\n" in path or "\r" in path:
        raise ValueError(f"Cannot represent worktree in restic exclude file: {path!r}")
    pattern = re.sub(r"([\\*?\[])", r"\\\1", path).replace("$", "[$]")
    return pattern[:-1] + f"[{pattern[-1]}]" if pattern[-1].isspace() else pattern


def scan(root, excludes):
    device = os.stat(root).st_dev

    def onerror(error):
        if error.filename == root or not isinstance(error, (FileNotFoundError, NotADirectoryError)):
            raise error

    for directory, dirs, files in os.walk(root, onerror=onerror):
        if ".git" in files:
            with suppress(FileNotFoundError, NotADirectoryError):
                if is_worktree(directory):
                    print(restic_pattern(directory), file=excludes)
                    dirs.clear()
                    continue
        descend = []
        for name in dirs:
            path = os.path.join(directory, name)
            if name in skip_names or path in skip_paths:
                continue
            with suppress(FileNotFoundError, NotADirectoryError):
                if os.lstat(path).st_dev == device:
                    descend.append(name)
        dirs[:] = descend
        for name in files:
            if name.endswith((".db", ".sqlite", ".sqlite3")):
                path = os.path.join(directory, name)
                with suppress(FileNotFoundError, NotADirectoryError):
                    info = os.lstat(path)
                    if stat.S_ISREG(info.st_mode) and info.st_size:
                        sys.stdout.buffer.write(os.fsencode(path) + b"\0")


with open(sys.argv[1]) as f:
    config = json.load(f)
skip_names = set(config["skipNames"])
skip_paths = set(config["skipPaths"])

with open(config["worktrees"], "w", errors="surrogateescape") as excludes:
    for root in config["roots"]:
        scan(root, excludes)
