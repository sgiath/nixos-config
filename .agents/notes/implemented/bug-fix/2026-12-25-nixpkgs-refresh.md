# Agent Note: keep the nixpkgs refresh buildable on Ceres and Vesta

Status: implemented

## Problem

The update to `cdaea047` broke both system builds. The first failure came from devenv's Nix
2.35 fork compiling against libgit2 2.0. Building with `--keep-going` exposed additional
compiler, dependency, packaging and nginx configuration failures.

## Decision

Keep the refreshed inputs together. The [workaround register](../../../../UPSTREAM-WORKAROUNDS.md#active-register)
records the affected packages and the conditions for removing their overrides.
Vesta's nginx workers use the system's soft file limit of 65536. The configured proxy targets
use IP addresses and require no runtime DNS resolver.

## Alternatives considered

Keeping nixpkgs at `23bf3288` let both systems build with the other updates, but held back
unrelated packages and left the same failures for the next refresh.

## Verification

Run `nix flake check` and build both systems with
`nix build --no-link --keep-going .#nixosConfigurations.{vesta,ceres}.config.system.build.toplevel`.
Run `devenv version` from both generated Home Manager profiles and check the package-specific
commands in the register before removing an override.
