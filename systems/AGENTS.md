# systems

## OVERVIEW

Per-host NixOS entry points (`ceres`, `pallas`, `vesta`, `juno1`, `hygiea`, and the installer `live`). Host directory name matches `networking.hostName`; deployed hosts are listed explicitly in `nixosConfigurations` in `flake.nix` (`live` is built separately as `packages.x86_64-linux.live-iso`).

## WHERE TO LOOK

| Task | Location | Notes |
| --- | --- | --- |
| Host roles/hardware | `<host>/default.nix` | `sgiath.enable`, `sgiath.hardware.*`, `sgiath.roles.*`, `home-manager.users.sgiath.imports = [ ./home ]` when host has HM extras, host-only secrets. |
| Host-only HM extras | `<host>/home/default.nix` | Host-specific user packages, work toggles, monitor/font tweaks (omitted when NixOS roles suffice, e.g. `juno1`). |
| Server service list | `<host>/services.nix` | `services.<name>.enable` and `sgiath.sites.<name>.enable` toggles; servers only. |
| Hardware details | `<host>/hardware.nix` | `nixpkgs.hostPlatform`, boot, filesystems, swap, low-level network. |
| Disk layout | `<host>/disko.nix` | Only where declarative disk layout exists. |
| Shared feature logic | `../modules/nixos/` | Do not duplicate shared module code in hosts. |

## CONVENTIONS

- `ceres`: x86_64 AMD desktop; `roles.desktop` + `roles.gaming`, `hardware.gpu = "amd"`, xanmod kernel in `hardware.nix`. Carries the build-signing key (`nix-signing-key` sops secret + `nix.settings.secret-key-files`) and the LAN yggdrasil peers.
- `pallas`: x86_64 Nvidia notebook; `roles.desktop` + `roles.laptop`, `hardware.gpu = "nvidia"`, `hardware.razer.enable`. No gaming role (dual-boot disk space).
- `vesta`: x86_64 headless home server; `roles.server`, `disko.nix`, `networking.wireguard.enable = false`; every service/site toggle lives in `services.nix`.
- `juno1`: aarch64 NVIDIA DGX Spark compute node; `sgiath.enable`, `hardware.dgx-spark.enable`, no host-only `home/` needed.
- `hygiea`: aarch64 Oracle Cloud VM without `sgiath.enable` or Home Manager users; Nebula lighthouse/relay, backup Pi-hole, append-only restic target, Gatus.
- `live`: x86_64 live installer ISO (`packages.x86_64-linux.live-iso`); kept outside `nixosConfigurations` so `update` does not treat it as a deployed host.
- Roles are additive; hardware options are one-of. Home Manager roles (`terminal`, `desktop`, `gaming`) are pushed from the NixOS side, so host homes do not repeat them.
- Host-only secrets (sops secrets that exist on exactly one machine) are declared in that host's `default.nix`, not in shared modules.
- Keep `default.nix` declarative and role-level; hardware UUIDs and disk topology stay out.
- Adding a new host requires both creating `systems/<host>/` and adding its name to `nixosConfigurations` in `flake.nix`.

## ANTI-PATTERNS

- Do not move generated hardware config into shared modules.
- Do not copy service definitions into host files; add/tune modules under `modules/nixos/services` or `modules/nixos/sites`.
- Do not gate shared modules on `networking.hostName`; add a role or hardware option, or put the host-only piece here.
- Do not treat `disko.nix` as optional cleanup; it is part of reproducible host state where present.

## VALIDATION

```bash
nixos-rebuild switch --sudo --flake '.#ceres'
update --vesta
```
