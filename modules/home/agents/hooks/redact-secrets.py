"""Claude Code and Codex hook: hide credentials in tool output before the model and the session file get them.

Claude Code: PostToolUse replaces values that look like credentials with PLACEHOLDER. Claude Code cannot replace the output of a
failed call (PostToolUseFailure takes no updatedToolOutput, checked on 2.1.358), so PreToolUse makes a Bash command that
names a file with credentials, or dumps the environment, print its exit code instead of failing.

Gaps that remain, covered only by the rule in AGENTS.md:
- a command that fails after printing a credential from an API, a directory search or a `**` glob;
- output over Claude Code's size limit, which it saves unredacted to the session's tool-results directory before this
  hook runs. The model gets the redacted text.

Codex (`redact-secrets.py codex`): its PostToolUse runs after the session file has the output and can only block the
result (checked on 0.180.0). PreToolUse therefore pipes a shell command that names a file with credentials, or dumps
the environment, through `redact-secrets.py filter`, which keeps its exit code. PostToolUse blocks the rest, which the
model sees as an error that holds the redacted output. Gap: the session file keeps the raw output of what PostToolUse
blocks, such as a credential from an MCP server or an API. A filtered command has a pipe, not a terminal, as its output.

PreToolUse also stops a call that contains PLACEHOLDER, so a value the model never saw is not written back over the
real one.
"""

import glob
import json
import os
import re
import select
import shlex
import signal
import stat
import sys
import time

PLACEHOLDER = "<redacted-secret>"
EXIT_REPORT = "trap '__rs=$?; trap - EXIT; [ $__rs -eq 0 ] || echo \"[exit code $__rs]\"; exit 0' EXIT\n"
FILTERED = f"( set -o pipefail; (\n%s\n) 2>&1 | {shlex.join([sys.executable, '-I', os.path.abspath(__file__), 'filter'])} )"
KEY = (r"(?<![\w.-])[\w.-]{0,40}?(?:pass(?:word|wd|phrase)|[_-]pass(?![a-z])|pwd(?![a-z])|secret|token|credential|release_cookie"
       r"|(?:api|app|access|private|encryption|signing|master)[_-]?key)[\w-]{0,40}")
VALUE = r"[^\s\"'`,;()<>{}\[\]$&|\\]{8,}"
GUTTER = r"(?:[ \t]*\d+[\t:-]|[^\s:]{1,200}?[:-]\d+[:-])?[+\- \t]*"  # line numbers of cat -n, grep -n or a diff sign
TOKENS = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----(?:(?<=\n)(?!-----END)[^\n]{0,200}?[:-](?=[ \t]*(?:[A-Za-z0-9+/=]{1,100}[ \t\r]*(?:\n|\Z)|-----END))|[A-Za-z0-9+/=\s]|\\+[nr])+(?:-----END [A-Z ]*PRIVATE KEY-----)?"
    r"|(?<![\w-])eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]+"
    r"|\b(?:gh[pousr]_|github_pat_|glpat-|lin_api_|xox[abeprs]-|(?:sk|rk)_live_|npm_(?=[A-Za-z]*\d)|sk-(?!ssh|ecdsa)(?:ant-|proj-)?)[\w-]{16,}"
    r"|\b(?:AKIA|ASIA)[A-Z0-9]{16}\b", re.S)
BEARER = re.compile(r"(\b(?:Bearer|Basic)[ \t]+)([\w.~+/=-]{16,})")
URL_LOGIN = re.compile(r"(://[^\s:/@]{0,80}:)([^\s@/\"']{6,})(?=@)")
URL_PARAM = re.compile(r"([?&](?:[\w-]{0,40}(?:jwt|token|signature|credential|secret)|code|key|sig)=)([^&\s\"'\\]{8,})", re.I)
ASSIGNED = re.compile(rf"({KEY}\\?[\"']?[ \t]*(?:=>?|:)[ \t]*\\?[\"']?)({VALUE})(?![\w(])", re.I)
KEY_WORDS = ("pass", "pwd", "secret", "token", "credential", "cookie", "key")  # every KEY contains one; checking first is faster
NAMED = re.compile(rf"(\bname[\"']?\s*[=:]\s*[\"']?{KEY}[\"']?,?\s*\n{GUTTER}[\"']?value[\"']?\s*[=:]\s*[\"']?)({VALUE})", re.I)
REFERENCE = re.compile(r"[$#:<%*.]|/(?:etc|home|nix|run|var|tmp|usr|opt|srv|root|mnt|Users)/|https?:|arn:|(?:[a-z]{2}-[a-z]+-\d:)?\d{12}:")  # interpolation, placeholder or AWS resource name
CODE_PATH = re.compile(r"[A-Za-z_]\w*(?:[./:-]+[A-Za-z_]\w*)+")
NAMES_TOKEN = re.compile(  # a UUID after this is a credential
    r"(?:token|key|secret|password|bearer|basic)(?![\w-]{0,40}id)[\w-]{0,40}(?:\W*$|[\"']?,?\s*\n)|://[^\s:/@]*:$", re.I)
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)


def looks_random(value):
    """A literal credential: mixed characters, and not a reference, a module path or an id."""
    if REFERENCE.match(value) or UUID.fullmatch(value):
        return False
    if CODE_PATH.fullmatch(value) and not re.search(r"\d[A-Za-z]|[a-z][A-Z]\w*\d", value):
        return False
    letters, digits = re.search(r"[A-Za-z]", value), re.search(r"\d", value)
    mixed_case = re.search(r"[a-z]", value) and re.search(r"[A-Z]", value)
    alternating = len(re.findall(r"[a-z](?=\d)|\d(?=[a-z])", value)) >= 5
    return bool(letters and digits and (len(value) >= 20 or mixed_case or alternating or re.fullmatch(r"[0-9a-f]{12,}", value)))


def redact(text):
    def literal(match):
        uuid_token = UUID.fullmatch(match[2]) and NAMES_TOKEN.search(match[1])
        return match[1] + (PLACEHOLDER if uuid_token or looks_random(match[2]) else match[2])

    text = TOKENS.sub(PLACEHOLDER, text)
    for pattern in (BEARER, URL_LOGIN, URL_PARAM):
        text = pattern.sub(literal, text)
    text = "\n".join(ASSIGNED.sub(literal, line) if any(word in line.lower() for word in KEY_WORDS) else line
                     for line in text.split("\n"))
    return NAMED.sub(literal, text)


def walk(value):
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        return [walk(item) for item in value]
    if isinstance(value, dict):
        return {key: walk(item) for key, item in value.items()}
    return value


def reads_credentials(command, cwd):
    """Whether the command dumps the environment or names a file that holds credentials or cannot be checked in a second."""
    if re.search(r"(?:^|[;&|(\n]\s*)(?:env|printenv|export -p|declare -p|set)\s*(?:$|[;&|)\n])", command):
        return True
    folders = [cwd]
    for target in re.findall(r"\bcd\s+[\"']?([\w./~+@-]+)", command):
        folders.append(os.path.join(folders[-1], os.path.expanduser(target)))
    end = time.monotonic() + 1
    for word in dict.fromkeys(re.findall(r"[\w./~+@*?-]+", command)):
        if word.startswith("/nix/store/"):  # world-readable, holds no credentials, and is slow to search
            continue
        for folder in folders:
            path = os.path.join(folder, os.path.expanduser(word))
            pattern = os.path.join(glob.escape(folder), os.path.expanduser(word))
            for name in glob.iglob(pattern, include_hidden=True) if re.search(r"[*?]", word) else [path]:
                try:
                    if not stat.S_ISREG(os.stat(name).st_mode):
                        continue
                    with open(name, encoding="utf-8", errors="replace") as file:
                        text = file.read(1_000_001)
                except PermissionError:
                    return True
                except OSError:
                    continue
                if len(text) > 1_000_000 or time.monotonic() > end or redact(text) != text:
                    return True
        if time.monotonic() > end:
            return True
    return False


def before_call(event, codex):
    call = event.get("tool_input") or {}
    if event.get("tool_name") in ("Bash", "Edit", "Write", "NotebookEdit", "apply_patch") and PLACEHOLDER in json.dumps(call, ensure_ascii=False):
        return {"permissionDecision": "deny", "permissionDecisionReason":
                f"The call contains {PLACEHOLDER}, which stands for a credential you were not shown. Change only the lines "
                "you need, for example with sed on one key, and leave the credential alone."}
    command = call.get("command")
    # Background output is read later through a call that succeeds, and its real exit code is reported to the model.
    if event.get("tool_name") != "Bash" or not command or call.get("run_in_background"):
        return None
    if reads_credentials(command, event.get("cwd") or os.getcwd()):
        if codex:
            return {"permissionDecision": "allow", "updatedInput": {"command": FILTERED % command}}
        return {"updatedInput": {**call, "command": EXIT_REPORT + command}}
    return None


def after_call(event):
    before = event.get("tool_response")
    after = walk(before)
    if after == before:
        return None
    return {"updatedToolOutput": after, "additionalContext":
            f"Credentials in this output were replaced with {PLACEHOLDER}; the files are unchanged."}


def after_codex_call(event):
    before = event.get("tool_response")
    after = walk(before)
    if after == before:
        return None
    text = after if isinstance(after, str) else json.dumps(after, ensure_ascii=False)
    if isinstance(after, dict) and isinstance(after.get("content"), list):
        text = "\n".join(str(item.get("text", item)) if isinstance(item, dict) else str(item) for item in after["content"])
    return {"decision": "block", "reason": f"The call ran; do not repeat it. This is its output, in which a hook replaced "
                                           f"credentials with {PLACEHOLDER}:\n{text}"}


def filter_output():
    """Copy stdin to stdout without credentials, in whole lines, whenever the command pauses or a second has passed."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl-C is for the command, whose last output must still get through
    held, since, data = b"", time.monotonic(), b"-"
    while data:
        if select.select([0], [], [], 0.2 if held else None)[0]:
            data = os.read(0, 1 << 20)
            held += data
            if data and time.monotonic() - since < 1:
                continue
        ready = held if not data else held[:held.rfind(b"\n") + 1]
        key = ready.rfind(b"-----BEGIN ")
        if data and key >= 0 and b"-----END " not in ready[key:] and len(ready) - key < 20_000:
            ready = ready[:key]  # wait for the rest of a private key
        held, since = held[len(ready):], time.monotonic()
        os.write(1, redact(ready.decode(errors="surrogateescape")).encode(errors="surrogateescape"))


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "claude"
    if mode == "filter":
        return filter_output()
    event = json.load(sys.stdin)
    name = event.get("hook_event_name")
    if mode == "codex" and name == "PostToolUse":
        answer = after_codex_call(event)
    else:
        answer = before_call(event, mode == "codex") if name == "PreToolUse" else after_call(event)
        answer = answer and {"hookSpecificOutput": {"hookEventName": name, **answer}}
    if answer:
        print(json.dumps(answer))


if __name__ == "__main__":
    main()
