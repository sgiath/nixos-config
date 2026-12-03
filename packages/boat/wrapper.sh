#!/usr/bin/env bash
# Nix owns the version: the CLI otherwise replaces its own binary every 6 hours
# after a command, and `boat self-update` does the same on demand.
expect_value=0
for arg in "$@"; do
  if [ "$expect_value" = 1 ]; then
    expect_value=0
    continue
  fi
  case "$arg" in
    --api-url | --org) expect_value=1 ;;
    -*) ;;
    self-update)
      echo "boat: this binary is managed by Nix; update packages/boat in ~/nixos instead." >&2
      exit 2
      ;;
    *) break ;;
  esac
done
export BOAT_NO_UPDATE=1
exec @out@/libexec/boat/boat "$@"
