#!/usr/bin/env bash
set -euo pipefail

# Accept a commit, tag or release version. Default to the latest master commit.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEFAULT_NIX="$SCRIPT_DIR/default.nix"
REPO=mikedilger/relay-tester
REF=${1:-}
if [[ -z "$REF" ]]; then
	echo "==> Fetching latest relay-tester commit..."
	REF=$(gh api "repos/$REPO/commits/master" --jq .sha)
	[[ "$REF" =~ ^[0-9a-f]{40}$ ]] || {
		echo "No master revision for $REPO" >&2; exit 1
	}
elif [[ ! "$REF" =~ ^[0-9a-fA-F]{7,40}$ && "$REF" != v* ]]; then
	REF="v$REF"
fi

CURRENT_REV=$(sed -n 's/^    rev = "\([^"]*\)";/\1/p' "$DEFAULT_NIX")
if [[ "$REF" == "$CURRENT_REV" ]]; then
	echo "==> Already at $REF, nothing to do"
	exit 0
fi

echo "==> Updating relay-tester from $CURRENT_REV to $REF"
SOURCE=$(nix flake prefetch --json "github:$REPO/$REF")
SRC_HASH=$(jq -er .hash <<<"$SOURCE")
SRC=$(jq -er .storePath <<<"$SOURCE")
VERSION=$(sed -n 's/^version = "\([^"]*\)".*/\1/p' "$SRC/Cargo.toml")
[[ -n "$VERSION" ]] || {
	echo "No package version in Cargo.toml" >&2; exit 1
}

echo "==> Computing cargo vendor hash..."
cd "$SCRIPT_DIR/../.."
log=$(mktemp)
trap 'rm -f "$log"' EXIT
# Only the vendor fetcher's own hash mismatch supplies cargoHash.
if nix build --impure --no-link --no-update-lock-file --inputs-from . --argstr src "$SRC" --expr '
  { src }:
  let
    pkgs = import (builtins.getFlake "nixpkgs") { system = builtins.currentSystem; };
  in pkgs.rustPlatform.fetchCargoVendor {
    src = builtins.storePath src;
    hash = pkgs.lib.fakeHash;
  }
' 2>"$log" || ! CARGO_HASH=$(awk '
  /hash mismatch in fixed-output derivation .*[-]cargo-deps-vendor-staging[.]drv/ { vendor = 1 }
  vendor && $1 == "got:" && $2 ~ /^sha256-[A-Za-z0-9+\/]{43}=$/ { print $2; found = 1; exit }
  END { exit !found }
' "$log"); then
	cat "$log" >&2
	echo "Could not determine cargoHash" >&2
	exit 1
fi

RECIPE=$(VERSION="$VERSION" SRC_HASH="$SRC_HASH" REF="$REF" CARGO_HASH="$CARGO_HASH" perl -0pe '
  s/^(  version = )"[^"]+";/$1"$ENV{VERSION}";/m or die "missing version in $ARGV\n";
  s/^(    hash = )"[^"]+";/$1"$ENV{SRC_HASH}";/m or die "missing hash in $ARGV\n";
  s/^(    rev = )"[^"]+";/$1"$ENV{REF}";/m or die "missing rev in $ARGV\n";
  s/^(  cargoHash = )"[^"]+";/$1"$ENV{CARGO_HASH}";/m or die "missing cargoHash in $ARGV\n";
' "$DEFAULT_NIX")
printf '%s\n' "$RECIPE" >"$DEFAULT_NIX"

echo "==> Updated relay-tester to $VERSION at $REF"
echo "Next step: nix build '.#relay-tester'"
