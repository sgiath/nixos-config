#!/usr/bin/env python3
"""Chromium native messaging host that hands external HTTP(S) URLs to gio open."""

import json
import struct
import subprocess
import sys
import urllib.parse

SYSTEMD_RUN = "@systemdRun@"
GIO = "@gio@"
MAX_MESSAGE_BYTES = 64 * 1024
MAX_URL_LENGTH = 32 * 1024
OPEN_TIMEOUT_SECONDS = 10


def validate_url(url: object) -> str | None:
    if not isinstance(url, str) or not url or len(url) > MAX_URL_LENGTH:
        return None
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in url):
        return None
    lowered = url.lower()
    if not (lowered.startswith("http://") or lowered.startswith("https://")):
        return None
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        return None
    return url


def read_message(stream) -> dict | None:
    header = stream.read(4)
    if not header:
        return None
    if len(header) != 4:
        raise ValueError("truncated native message header")
    length = struct.unpack("=I", header)[0]
    if length == 0 or length > MAX_MESSAGE_BYTES:
        raise ValueError(f"invalid native message length: {length}")
    body = stream.read(length)
    if len(body) != length:
        raise ValueError("truncated native message body")
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid native message JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError("native message must be a JSON object")
    return payload


def write_message(stream, payload: dict) -> None:
    encoded = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    stream.write(struct.pack("=I", len(encoded)))
    stream.write(encoded)
    stream.flush()


def open_url(
    url: object,
    *,
    runner=subprocess.run,
    systemd_run: str = SYSTEMD_RUN,
    gio: str = GIO,
) -> tuple[bool, str | None]:
    valid_url = validate_url(url)
    if valid_url is None:
        return False, "invalid url"

    # --expand-environment=no prevents systemd from expanding $VAR or collapsing
    # $$ in the URL. gio open launches the registered browser asynchronously and
    # exits immediately with its real status, so --wait confirms launch without
    # blocking on a newly started browser; KillMode=process keeps that browser
    # alive in its own transient app.slice unit after gio exits.
    cmd = [
        systemd_run,
        "--user",
        "--quiet",
        "--wait",
        "--collect",
        "--slice=app.slice",
        "--expand-environment=no",
        "--property=KillMode=process",
        "--description=Open link from Cinny",
        "--",
        gio,
        "open",
        "--",
        valid_url,
    ]
    try:
        result = runner(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
            timeout=OPEN_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return False, "systemd-run timed out"
    except OSError as exc:
        return False, str(exc)

    if result.returncode != 0:
        err = (result.stderr or "").strip() or f"systemd-run exited {result.returncode}"
        return False, err
    return True, None


def handle_stream(stdin, stdout, *, opener=open_url) -> int:
    while True:
        try:
            message = read_message(stdin)
        except ValueError as exc:
            print(f"cinny-open-external: {exc}", file=sys.stderr)
            return 1
        if message is None:
            return 0
        ok, err = opener(message.get("url"))
        if ok:
            write_message(stdout, {"ok": True})
        else:
            print(f"cinny-open-external: {err}", file=sys.stderr)
            write_message(stdout, {"ok": False, "error": err or "failed to open url"})


def main() -> int:
    return handle_stream(sys.stdin.buffer, sys.stdout.buffer)


if __name__ == "__main__":
    raise SystemExit(main())
