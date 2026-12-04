# Agent Note: Plain NixOS flake wiring without Snowfall Lib

Status: implemented

## Problem

The repository used Snowfall Lib on top of `flake-utils-plus` (`FUP`), plus `nixos-generators` for the live installer ISO. That stack accumulated three compounding problems:

- Upstream `flake-utils-plus` closed issue #162 (PR #163 and #164, 2026-12-04) by keeping `nixpkgs.pkgs = selectedNixpkgs` and documenting that host modules cannot set `nixpkgs.config`. That permanently broke two hosts: Ceres (`modules/nixos/gaming/role.nix` sets `nixpkgs.config.problems.handlers."gtk+".broken = "warn"`) and Juno1 (`graham33/nixos-dgx-spark` unconditionally sets `nixpkgs.config.{allowUnfree,cudaSupport,cudaCapabilities}`).
- `snowfallorg/lib` stopped shipping updates (last commit July 2026, calling for maintainers), stayed pinned to a 2024 `flake-utils-plus` revision, forced a vendored fork (`vendor/flake-utils-plus-fixed/`), rewrote `pkgs` in module `default.nix` files without Stylix overlays, encoded architecture and `sgiath@` user names in directory trees, and exported broken `x86_64-darwin` outputs.
- `nixos-generators` was deprecated as of NixOS 25.05 in favor of nixpkgs's built-in image modules, and `treefmt-nix` only wrapped `nixfmt`, which nixpkgs already provides via `pkgs.nixfmt-tree`.

## Decision

Replace `snowfall-lib`, `vendor/flake-utils-plus-fixed/`, `nixos-generators`, and `treefmt-nix` with plain `nixpkgs.lib.nixosSystem` wiring in `flake.nix`:

- **Explicit host builder (`mkHost`).** `flake.nix` defines a single `mkHost` calling `nixpkgs.lib.nixosSystem` without the legacy `system` argument (every host declares `nixpkgs.hostPlatform`), applying `nixpkgs.config.allowUnfree = true`, `allOverlays`, `system.configurationRevision`, `nix.registry.self.flake = self`, `nix.package = lib.mkDefault pkgs.nixVersions.latest`, and Home Manager (`useGlobalPkgs = true`, `useUserPackages = false`, `extraSpecialArgs = { inherit inputs; }`, `sharedModules = externalHomeModules ++ [ ./modules/home ]`). Host modules compose `nixpkgs.config` natively.
- **Flat `systems/<host>/` with colocated `systems/<host>/home/`.** Drop Snowfall's `<arch>/` and `sgiath@` directory layers and remove `homes/`. Hosts with host-only Home Manager settings (`ceres`, `pallas`, `vesta`, `live`) import `./home` explicitly via `home-manager.users.sgiath.imports = [ ./home ]` in `systems/<host>/default.nix`. `juno1` needs no host-only home file, and `hygiea` has zero Home Manager users. Deployed hosts are listed explicitly in `nixosConfigurations` in `flake.nix`.
- **Explicit aggregators and direct `pkgs.sgiath`.** `modules/nixos/default.nix`, `modules/home/default.nix`, `overlays/default.nix`, `checks/default.nix`, `packages/default.nix`, and `shells/default.nix` replace filesystem auto-discovery. Local packages are exposed lazily at `pkgs.sgiath` and filtered by `lib.meta.availableOn` for `packages.<system>`. Module callers use `pkgs.sgiath.*` directly; the `namespace` argument is removed.
- **Native live ISO as `packages.x86_64-linux.live-iso`.** `systems/live/default.nix` adds `networking.hostName = "live"` and the two `wantedBy` overrides (`sshd`, `wpa_supplicant`) previously supplied by `nixos-generators/formats/install-iso.nix`, stays out of `nixosConfigurations` so `update` never treats it as a deployed host, and exposes `config.system.build.isoImage` as `.#live-iso`. `live-install` enforces membership in `nixosConfigurations` and a literal `x86_64-linux` host platform before any disk step.
- **Built-in formatter and pruned exports.** `formatter` uses `pkgs.nixfmt-tree`. Outputs are restricted to `x86_64-linux` and `aarch64-linux`, and unused Snowfall exports (`overlays`, named `nixosModules`/`homeModules`, `homeConfigurations`, `darwinModules`, `snowfall`, `templates`, `pkgs`, `lib`) are removed.

## Alternatives considered

- **Keep `vendor/flake-utils-plus-fixed/`.** Carries an indefinite local fork of an unmaintained framework stack just to preserve host-level `nixpkgs.config`.
- **Switch `follows` to upstream `flake-utils-plus`.** Impossible without re-scoping Ceres's GTK2 handler globally and patching or working around `graham33/nixos-dgx-spark`'s unconditional `nixpkgs.config` definitions, while still depending on unmaintained `snowfallorg/lib`.
- **Migrate to `flake-parts`.** Adds a new external framework dependency and module-evaluation layer for a personal repository with two Linux architectures, five hosts, one ISO, one devShell, and three checks.
- **Adopt `manic-systems/tack` alongside the refactor.** Trades one third-party Nix evaluator for a ~1,600-line vendored flake resolver that shipped v2.0.0 days earlier with active transitive-lock and `?dir=` bugs, does not replace the 13 `packages/*/update.sh` scripts, and would break `nix-diff` migration equivalence. Plain `flake.nix` keeps switching to `tack` trivial later if it matures.

## Consequences

- Adding a new host requires both creating `systems/<host>/` and adding its name to `nixosConfigurations` in `flake.nix`.
- Adding a new top-level module group requires adding it to `modules/nixos/default.nix` or `modules/home/default.nix`; adding a new check requires adding it to `checks/default.nix`.
- Snowfall's `default.nix` channel-`pkgs` substitution bug is gone; every module sees final `pkgs` including Stylix overlays. Existing `default.nix` + `role.nix`/`base.nix` splits were left untouched to keep the migration diff focused.
- `burn-iso`, `update`, and `REINSTALL.md` target `.#live-iso` instead of `.#install-isoConfigurations.live`; hosts run the old `update`/`burn-iso` until switched once.
- Removing `snowfall-flake-utils-plus-deferred-config` from `UPSTREAM-WORKAROUNDS.md` to *Resolved history* waits on Phase C rollout: activating Ceres, native aarch64 build on Juno1, and post-switch runtime verification of the Nix registry, `NIX_PATH`, and overlaid packages.
