"""Patch T3 Code's unpacked SEA peerOrigin guard to allow T3CODE_TRUSTED_NETWORKS.

Upstream minifies and code-splits the SEA CLI into content-hashed chunks under
sea/assets/, so a line-oriented unified diff cannot track peerOrigin across
releases. This script locates the single peerOrigin definition across
sea/assets/*.mjs, scans its body while rejecting regex/division tokens so it
cannot overrun into a neighbor, verifies the executable plain-http guard and
its rejecting return branch, wraps only that tailnet call with the
T3CODE_TRUSTED_NETWORKS helper, and appends the pure-ASCII helper function.

Usage: patch-trusted-networks.py <assets directory>
"""

import re
import sys
from pathlib import Path

IDENT = r"[A-Za-z_$][A-Za-z0-9_$]*"
HELPER_NAME = "__sgiathIsTrustedNetworkOrTailnetHost"

# Matches minified or unminified definitions of peerOrigin:
#   const peerOrigin = (url) => {
#   ...,peerOrigin=e=>{
#   }peerOrigin=e=>{
#   function peerOrigin(e){
PEER_ORIGIN_DEF_RE = re.compile(
    rf"(?:(?:^|[;,\n}}])\s*|(?<![A-Za-z0-9_$])(?:const|let|var)\s+)peerOrigin\s*=\s*"
    rf"(?:\(\s*(?P<url_p>{IDENT})\s*\)|(?P<url_b>{IDENT}))\s*=>\s*\{{|"
    rf"(?<![A-Za-z0-9_$])function\s+peerOrigin\s*\(\s*(?P<url_f>{IDENT})\s*\)\s*\{{"
)

HELPER_JS = f"""// Local patch (sgiath/nixos packages/t3code-nightly/patch-trusted-networks.py):
// T3CODE_TRUSTED_NETWORKS lists CIDRs and exact host names of an encrypted
// overlay such as Nebula, comma-separated. Plain-http links to those hosts
// carry credentials no less safely than links over the tailnet. Names
// match exactly, without a trailing dot, so they should be pinned to
// overlay addresses (e.g. /etc/hosts) rather than left to any resolver.
function {HELPER_NAME}(isTailnetHost, host) {{
\tif (isTailnetHost(host)) return true;
\tconst net = process.getBuiltinModule("node:net");
\tconst name = host.toLowerCase().replace(/^\\[|\\]$/gu, "");
\tconst addresses = new net.BlockList();
\tconst names = [];
\tfor (const entry of (process.env.T3CODE_TRUSTED_NETWORKS ?? "").split(",")) {{
\t\tconst value = entry.trim().toLowerCase();
\t\tif (value === "") continue;
\t\tconst [address, bits, ...rest] = value.split("/");
\t\tconst family = net.isIP(address);
\t\tif (bits === void 0 && family === 0 && /^[a-z0-9-]+(\\.[a-z0-9-]+)+$/u.test(value)) names.push(value);
\t\telse if (rest.length === 0 && family !== 0 && /^\\d+$/u.test(bits ?? "") && Number(bits) <= (family === 4 ? 32 : 128)) addresses.addSubnet(address, Number(bits), `ipv${{family}}`);
\t\telse throw new Error(`T3CODE_TRUSTED_NETWORKS: "${{entry.trim()}}" is neither a CIDR nor a host name.`);
\t}}
\tconst family = net.isIP(name);
\treturn family === 0 ? names.includes(name) : addresses.check(name, `ipv${{family}}`);
}}"""


def scan_peer_origin_body(text: str, open_brace: int) -> tuple[int, bytearray]:
    """Scan peerOrigin's `{...}` block, returning (close_brace, code_mask).

    code_mask[offset] is 1 for executable JS code inside peerOrigin (including
    `${...}` expressions inside template literals) and 0 inside string literals,
    template text, and comments. Bare `/` in code mode is rejected so regex
    literals can never confuse brace depth and overrun into a sibling function.
    """
    if text[open_brace] != "{":
        raise ValueError("expected '{' at peerOrigin body start")
    stack = ["code"]
    mask = bytearray(b"\x01")
    i = open_brace + 1
    n = len(text)
    while i < n:
        mode = stack[-1]
        ch = text[i]
        if mode == "template":
            if ch == "\\":
                step = min(2, n - i)
                mask.extend(b"\x00" * step)
                i += step
                continue
            if ch == "`":
                stack.pop()
                mask.append(0)
                i += 1
                continue
            if ch == "$" and i + 1 < n and text[i + 1] == "{":
                stack.append("code")
                mask.extend(b"\x00\x00")
                i += 2
                continue
            mask.append(0)
            i += 1
            continue

        if ch in ("'", '"'):
            quote = ch
            mask.append(0)
            i += 1
            while i < n:
                c = text[i]
                if c == "\\":
                    step = min(2, n - i)
                    mask.extend(b"\x00" * step)
                    i += step
                    continue
                if c == quote:
                    mask.append(0)
                    i += 1
                    break
                if c == "\n":
                    raise ValueError("unterminated string literal in peerOrigin")
                mask.append(0)
                i += 1
            else:
                raise ValueError("unterminated string literal in peerOrigin")
            continue
        if ch == "`":
            stack.append("template")
            mask.append(0)
            i += 1
            continue
        if ch == "/":
            if i + 1 < n and text[i + 1] == "/":
                nl = text.find("\n", i + 2)
                end = n if nl == -1 else nl + 1
                mask.extend(b"\x00" * (end - i))
                i = end
                continue
            if i + 1 < n and text[i + 1] == "*":
                end = text.find("*/", i + 2)
                if end == -1:
                    raise ValueError("unterminated block comment in peerOrigin")
                end += 2
                mask.extend(b"\x00" * (end - i))
                i = end
                continue
            raise ValueError("unexpected '/' in peerOrigin body (regex literal or division)")
        if ch == "{":
            stack.append("code")
            mask.append(1)
            i += 1
            continue
        if ch == "}":
            stack.pop()
            if not stack:
                mask.append(1)
                return i, mask
            mask.append(0 if stack[-1] == "template" else 1)
            i += 1
            continue
        mask.append(1)
        i += 1
    raise ValueError("unterminated peerOrigin block")


def is_executable(mask: bytearray, start: int, end: int) -> bool:
    return start < end and all(mask[start:end])


def patch_assets(assets_dir: Path) -> Path:
    assert HELPER_JS.isascii(), "injected helper must stay pure ASCII"
    assets = sorted(assets_dir.glob("*.mjs"))
    if not assets:
        sys.exit(f"ERROR: no *.mjs assets found in {assets_dir}")

    matches: list[tuple[Path, str, re.Match[str]]] = []
    for asset in assets:
        text = asset.read_text(encoding="utf-8")
        for m in PEER_ORIGIN_DEF_RE.finditer(text):
            matches.append((asset, text, m))

    if len(matches) != 1:
        files = sorted({str(asset) for asset, _, _ in matches})
        sys.exit(
            f"ERROR: expected 1 peerOrigin definition across {assets_dir}/*.mjs, "
            f"found {len(matches)} in {len(files)} file(s): {' '.join(files)}"
        )

    asset, text, def_match = matches[0]
    if HELPER_NAME in text:
        sys.exit(f"ERROR: {asset} already contains {HELPER_NAME}")

    url_param = def_match.group("url_p") or def_match.group("url_b") or def_match.group("url_f")
    open_brace = def_match.end() - 1
    try:
        close_brace, code_mask = scan_peer_origin_body(text, open_brace)
    except ValueError as err:
        sys.exit(f"ERROR: failed to scan peerOrigin body in {asset}: {err}")

    body = text[open_brace : close_brace + 1]
    parsed_match = re.match(
        rf"\{{\s*(?:const|let|var)\s+(?P<parsed>{IDENT})\s*=\s*URL\.parse\(\s*{re.escape(url_param)}\s*\)\s*[;,]",
        body,
    )
    if parsed_match is None or not is_executable(
        code_mask, parsed_match.start(), parsed_match.end()
    ):
        sys.exit(f"ERROR: peerOrigin in {asset} does not start with URL.parse({url_param})")

    parsed = parsed_match.group("parsed")
    p = re.escape(parsed)
    guard_re = re.compile(
        rf"(?P<proto>(?<![A-Za-z0-9_$]){p}\.protocol\s*===\s*)(?P<q>['\"`])http:(?P=q)"
        rf"(?P<checks>\s*&&\s*!(?P<loopback>{IDENT})\(\s*{p}\.hostname\s*\)"
        rf"\s*&&\s*(?P<tailnet_call>!(?P<tailnet>{IDENT})\(\s*{p}\.hostname\s*\)))"
        rf"(?=\s*[?)])"
    )
    guard_matches = list(guard_re.finditer(body))
    if len(guard_matches) != 1:
        sys.exit(
            f"ERROR: expected 1 plain-http loopback/tailnet guard in peerOrigin ({asset}), "
            f"found {len(guard_matches)}"
        )

    guard = guard_matches[0]
    if not (
        is_executable(code_mask, guard.start("proto"), guard.end("proto"))
        and is_executable(code_mask, guard.start("checks"), guard.end("checks"))
    ):
        sys.exit(f"ERROR: matched plain-http guard in {asset} is not executable code")

    # Confirm the matched condition directly controls the rejecting return branch
    # (minified `return ... ? fail(new Err({...}))` or unminified `if (...) return fail(...)`).
    # Disallow line terminators immediately after `return` so ASI cannot split it off.
    branch_re = re.compile(
        rf"^\s*(?:(?P<op_q>\?)\s*|(?P<op_r>\)\s*(?:\{{\s*)?return(?![A-Za-z0-9_$]))[ \t]+)"
        rf"(?P<ctor>{IDENT}(?:\.{IDENT})*\(\s*new\s+{IDENT}\(\s*\{{\s*reason\s*:\s*)"
        rf"(?P<rq>['\"`])unreachable(?P=rq)"
        rf"(?P<sep>\s*,\s*message\s*:\s*)"
        rf"`\$\{{{p}\.origin\}} is plain http, which would send the link's credentials unencrypted\. "
        rf"Use its https address, or its Tailscale address\.`"
        rf"(?P<close>\s*,?\s*\}}\s*\)\s*\))"
    )
    branch = branch_re.match(body[guard.end() :])
    is_ternary = branch is not None and branch.group("op_q") is not None
    op_group = "op_q" if is_ternary else "op_r"
    if branch is None or not all(
        is_executable(
            code_mask, guard.end() + branch.start(group), guard.end() + branch.end(group)
        )
        for group in (op_group, "ctor", "sep", "close")
    ):
        sys.exit(
            f"ERROR: plain-http guard in peerOrigin ({asset}) does not directly return "
            "the expected unreachable rejection"
        )

    stmt_start = parsed_match.end()
    brace_depth = 0
    paren_depth = 0
    for idx in range(parsed_match.end(), guard.start()):
        if not code_mask[idx]:
            continue
        ch = body[idx]
        if ch == "(":
            paren_depth += 1
        elif ch == ")":
            paren_depth -= 1
        elif ch == "{":
            brace_depth += 1
        elif ch == "}":
            brace_depth -= 1
            if brace_depth == 0 and paren_depth == 0:
                stmt_start = idx + 1
        elif ch == ";" and brace_depth == 0 and paren_depth == 0:
            stmt_start = idx + 1
    expected_paren_depth = 0 if is_ternary else 1
    stmt_head_re = (
        r"^\s*(?P<kw>return)(?![A-Za-z0-9_$])[ \t]*[^\s]"
        if is_ternary
        else r"^\s*(?P<kw>if)\s*\("
    )
    stmt_head = re.match(stmt_head_re, body[stmt_start : guard.end()])
    if (
        brace_depth != 0
        or paren_depth != expected_paren_depth
        or stmt_head is None
        or not is_executable(
            code_mask, stmt_start + stmt_head.start("kw"), stmt_start + stmt_head.end("kw")
        )
    ):
        sys.exit(
            f"ERROR: plain-http guard statement in peerOrigin ({asset}) does not start "
            "with the expected top-level return/if control flow"
        )

    tailnet = guard.group("tailnet")
    call_start = open_brace + guard.start("tailnet_call")
    call_end = open_brace + guard.end("tailnet_call")
    replacement = f"!{HELPER_NAME}({tailnet},{parsed}.hostname)"

    patched = f"{text[:call_start]}{replacement}{text[call_end:]}\n{HELPER_JS}\n"
    if text.isascii() and not patched.isascii():
        sys.exit(f"ERROR: patching {asset} introduced non-ASCII characters")

    asset.write_text(patched, encoding="utf-8")
    print(
        f"patch-trusted-networks: patched {asset.name} (tailnet={tailnet})",
        file=sys.stderr,
    )
    return asset


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    patched = patch_assets(Path(sys.argv[1]))
    print(patched)


if __name__ == "__main__":
    main()
