"""Patch T3 Code's unpacked SEA peerOrigin guard to allow T3CODE_TRUSTED_NETWORKS.

The nightly SEA splits minified JS across content-hashed assets. Match the
entire peerOrigin function so a changed guard fails the build. Replace only
its LAN exception and the corresponding error text. Keep sendsInClear intact
because T3 also uses it to prevent link downgrades.

Usage: patch-trusted-networks.py <assets directory>
"""

import re
import sys
from pathlib import Path

IDENT = r"[A-Za-z_$][A-Za-z0-9_$]*"
HELPER_NAME = "__sgiathIsTrustedNetworkHost"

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
function {HELPER_NAME}(host) {{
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
    # T3 0.1.19-nightly.20261227.6872 keeps the predicate names but
    # mangles the URL, effect functions and error constructor on each build.
    body = re.compile(
        rf"(?:let|const|var) (?P<url>{IDENT})=URL\.parse\({re.escape(url_param)}\);"
        r"return (?P=url)===null\|\|(?P=url)\.protocol!==`https:`&&(?P=url)\.protocol!==`http:`\?"
        rf"(?P<fail>{IDENT})\(new (?P<error>{IDENT})\(\{{reason:`unreachable`,"
        r"message:`That address is not an http or https address\.`\}\)\):"
        r"sendsInClear\((?P=url)\)&&!(?P<lan>isLanAddress)\((?P=url)\.hostname\)\?"
        r"(?P=fail)\(new (?P=error)\(\{reason:`unreachable`,"
        r"message:`\$\{(?P=url)\.origin\} is plain http(?P<message> to an address outside the private LAN [^`$\\]+)`\}\)\):"
        rf"{IDENT}\((?P=url)\.origin\)\}}"
    ).match(text, def_match.end())
    if body is None:
        sys.exit(f"ERROR: unexpected peerOrigin LAN guard or rejection in {asset}")

    patched = (
        text[:body.start("lan")]
        + HELPER_NAME
        + text[body.end("lan"):body.start("message")]
        + " outside the trusted networks. Use https or a trusted overlay address."
        + text[body.end("message"):]
        + f"\n{HELPER_JS}\n"
    )
    if text.isascii() and not patched.isascii():
        sys.exit(f"ERROR: patching {asset} introduced non-ASCII characters")

    asset.write_text(patched, encoding="utf-8")
    print(
        f"patch-trusted-networks: patched {asset.name}",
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
