#!/usr/bin/env bash
set -euo pipefail

# Usage:
#   ./update.sh           # Update to latest version
#   ./update.sh 0.5.1     # Update to specific version

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEFAULT_NIX="${SCRIPT_DIR}/default.nix"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

if [[ -n "${1:-}" ]]; then
	VERSION="${1#v}"
	echo "==> Updating gh-pr-artifact to specified version ${VERSION}"
else
	echo "==> Fetching latest gh-pr-artifact version from GitHub..."
	LATEST_TAG="$(gh api repos/github/gh-pr-artifact/releases/latest --jq '.tag_name')"
	VERSION="${LATEST_TAG#v}"
	echo "    Latest version: ${VERSION}"
fi

VERSION_LINE="$(grep -m1 'version = "' "${DEFAULT_NIX}")"
CURRENT_VERSION="${VERSION_LINE#*version = \"}"
CURRENT_VERSION="${CURRENT_VERSION%%\"*}"
if [[ "${VERSION}" == "${CURRENT_VERSION}" ]]; then
	echo "==> Already at version ${VERSION}, nothing to do"
	exit 0
fi

echo "==> Updating from ${CURRENT_VERSION} to ${VERSION}"

echo "==> Computing source hash..."
SRC_JSON="$(nix flake prefetch --json "github:github/gh-pr-artifact/v${VERSION}")"
SRC_HASH="$(jq -r '.hash' <<<"${SRC_JSON}")"
echo "    Source hash: ${SRC_HASH}"

# The Go vendor hash comes from building this flake's own goModules with a
# placeholder hash; any failure puts the previous default.nix back.
BACKUP="$(mktemp)"
cp "${DEFAULT_NIX}" "${BACKUP}"
restore() {
	if [[ -n "${BACKUP}" ]]; then
		cp "${BACKUP}" "${DEFAULT_NIX}"
		rm -f "${BACKUP}"
	fi
}
trap restore EXIT

VERSION="${VERSION}" SRC_HASH="${SRC_HASH}" perl -0pi -e '
  s/version = "[^"]+";/version = "$ENV{VERSION}";/;
  s#(repo = "gh-pr-artifact";\n\s+rev = "v\$\{finalAttrs\.version\}";\n\s+hash = ")[^"]+(";)#$1$ENV{SRC_HASH}$2#;
  s#vendorHash = "[^"]+";#vendorHash = lib.fakeHash;#;
' "${DEFAULT_NIX}"

echo "==> Computing Go vendor hash..."
BUILD_OUTPUT="$(nix build --no-link "${REPO_ROOT}#gh-pr-artifact.goModules" 2>&1 || true)"
VENDOR_HASH="$(grep -oP 'got:\s+\Ksha256-[A-Za-z0-9+/]+=*' <<<"${BUILD_OUTPUT}" | tail -1 || true)"
if [[ -z "${VENDOR_HASH}" ]]; then
	echo "ERROR: Could not determine Go vendor hash" >&2
	echo "Build output:"
	echo "${BUILD_OUTPUT}"
	exit 1
fi
echo "    Vendor hash: ${VENDOR_HASH}"

VENDOR_HASH="${VENDOR_HASH}" perl -0pi -e '
  s#vendorHash = lib\.fakeHash;#vendorHash = "$ENV{VENDOR_HASH}";#;
' "${DEFAULT_NIX}"

if ! grep -Fq "version = \"${VERSION}\";" "${DEFAULT_NIX}"; then
	echo "ERROR: version was not updated in ${DEFAULT_NIX}" >&2
	exit 1
fi
if ! grep -Fq "hash = \"${SRC_HASH}\";" "${DEFAULT_NIX}"; then
	echo "ERROR: source hash was not updated in ${DEFAULT_NIX}" >&2
	exit 1
fi
if ! grep -Fq "vendorHash = \"${VENDOR_HASH}\";" "${DEFAULT_NIX}"; then
	echo "ERROR: vendor hash was not updated in ${DEFAULT_NIX}" >&2
	exit 1
fi

rm -f "${BACKUP}"
BACKUP=""

echo "==> Done! Updated gh-pr-artifact to version ${VERSION}"
echo "Next step: nix build '.#gh-pr-artifact'"
