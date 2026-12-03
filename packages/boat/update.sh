#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEFAULT_NIX="${SCRIPT_DIR}/default.nix"
RELEASES="https://github.com/ariana-dot-dev/agent-server/releases/download"

# Assign before use: a failing `$(curl ...)` passed straight as an argument
# would not stop the script.
if [[ $# -gt 0 ]]; then
	VERSION="$1"
else
	LATEST="$(curl -fsSL 'https://boat.dev/api/boat/cli/version?channel=prod&platform=linux-x64')"
	VERSION="$(jq -er .version <<<"${LATEST}")"
fi
VERSION="${VERSION#v}"

CURRENT="$(sed -n 's/^  version = "\(.*\)";$/\1/p' "${DEFAULT_NIX}")"
if [[ "${VERSION}" == "${CURRENT}" ]]; then
	echo "boat already at ${VERSION}"
	exit 0
fi

echo "==> boat: ${CURRENT} -> ${VERSION}"

prefetch() {
	local asset="$1" json
	# Runs inside $(...), where set -e is off: fail explicitly, and on a missing hash.
	json="$(nix store prefetch-file --json "${RELEASES}/boat-cli-v${VERSION}/${asset}")" || return 1
	jq -er .hash <<<"${json}"
}

# Fetch both before touching default.nix so a missing platform leaves it unchanged.
X86_HASH="$(prefetch boat-linux-x64)"
ARM_HASH="$(prefetch boat-linux-arm64)"

sed -i \
	-e "s|^  version = \".*\";$|  version = \"${VERSION}\";|" \
	-e "/asset = \"boat-linux-x64\";/{n;s|hash = \".*\";|hash = \"${X86_HASH}\";|}" \
	-e "/asset = \"boat-linux-arm64\";/{n;s|hash = \".*\";|hash = \"${ARM_HASH}\";|}" \
	"${DEFAULT_NIX}"

echo "==> Done"
echo "Next step: nix build '.#boat'"
