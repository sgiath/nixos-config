#!/usr/bin/env bash
set -euo pipefail

# Usage:
#   ./update.sh           # Update to latest version
#   ./update.sh 2.23.0    # Update to specific version
#
# Updates version, source hash, and npm dependencies hash in default.nix.
# Does NOT update image hashes - use update-img-hashes.sh for that.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEFAULT_NIX="${SCRIPT_DIR}/default.nix"

# Get version - either from argument or latest from GitHub
if [[ -n "${1:-}" ]]; then
  VERSION="$1"
  echo "==> Updating 5etools to specified version ${VERSION}"
else
  echo "==> Fetching latest 5etools version from GitHub..."
  LATEST_TAG=$(gh api repos/5etools-mirror-3/5etools-src/releases/latest --jq '.tag_name')
  VERSION="${LATEST_TAG#v}"
  echo "    Latest version: ${VERSION}"
fi

CURRENT_VERSION=$(grep 'version = "' "${DEFAULT_NIX}" | head -1 | sed 's/.*version = "\([^"]*\)".*/\1/')
if [[ "${VERSION}" == "${CURRENT_VERSION}" ]]; then
  echo "==> Already at version ${VERSION}, nothing to do"
  exit 0
fi

echo "==> Updating from ${CURRENT_VERSION} to ${VERSION}"

echo "==> Downloading source..."
SOURCE=$(nix store prefetch-file --json --unpack \
  "https://github.com/5etools-mirror-3/5etools-src/releases/download/v${VERSION}/5etools-v${VERSION}.zip")
SRC_HASH=$(jq -er .hash <<<"$SOURCE")
SRC=$(jq -er .storePath <<<"$SOURCE")
echo "==> Computing npm dependencies hash..."
NPM_DEPS_HASH=$(prefetch-npm-deps "$SRC/package-lock.json")

RECIPE=$(VERSION="$VERSION" SRC_HASH="$SRC_HASH" NPM_DEPS_HASH="$NPM_DEPS_HASH" perl -0pe '
  s/^(  version = )"[^"]+";/$1"$ENV{VERSION}";/m or die "missing version in $ARGV\n";
  s/^(    hash = )"[^"]+";/$1"$ENV{SRC_HASH}";/m or die "missing hash in $ARGV\n";
  s/^(  npmDepsHash = )"[^"]+";/$1"$ENV{NPM_DEPS_HASH}";/m or die "missing npmDepsHash in $ARGV\n";
' "$DEFAULT_NIX")
printf '%s\n' "$RECIPE" >"$DEFAULT_NIX"

echo "==> Done! Updated default.nix to version ${VERSION}"
echo ""
echo "Next steps:"
echo "  1. Test the build: nix build '.#dnd5etools'"
echo "  2. If images changed, run: ./update-img-hashes.sh ${VERSION}"
echo "  3. Commit changes"
