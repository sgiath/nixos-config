# nixos

Personal NixOS/Home Manager flake under the `sgiath` option and package namespace.
Hosts: `ceres` (daily AMD desktop), `pallas` (NVIDIA notebook, Windows dual boot), `vesta` (office home server),
`juno<N>` (headless aarch64 NVIDIA DGX Spark, `juno1` first), `hygiea` (aarch64 OCI Frankfurt VM without
`sgiath.enable`: backup Nebula lighthouse/relay, backup Pi-hole, append-only restic target, Gatus), plus the `live`
installer ISO (`packages.x86_64-linux.live-iso`).

Subdirectory guides live in `modules/nixos/AGENTS.md`, `modules/home/AGENTS.md`, `packages/AGENTS.md`, and
`systems/AGENTS.md`. Detailed service and install docs live in `README.md`, `packages/auto-review/README.md`, and module
comments.

## Commands

```bash
nix develop                         # nixd, nil, shfmt, prettier, sops, update helpers
nixfmt <file.nix>
nix flake check                     # skill-references, drive-plan-status, shell-safety
nix build '.#<package>'
nix build '.#live-iso'
./scripts/update-inputs.sh          # bumps release pins, package updaters, Executor tag; builds changed packages
nix flake update
update --refresh                    # update-inputs.sh + nix flake update + update
update [--ceres|--vesta|--pallas|--juno1|--hygiea|--iso|--no-commit]
nixos-rebuild switch --sudo --flake '.#<host>'
```

- `update` validates (checks, eval of every host, target build), formats changed Nix files, commits/pushes (skip with
  `--no-commit`), and switches; see `README.md`. On `--refresh` updater failure it keeps the log in
  `$XDG_STATE_HOME/update/` and opens a T3 thread in `~/nixos`.
- Treat `clear-cache` (Nix GC, Docker prune, journal vacuum) as destructive maintenance.

## Rules

- Work directly on `master` in `~/nixos`; the global worktree default does not apply here. Other threads may have
  uncommitted edits: stage and commit only your own paths.
- New files must be `git add`ed before Nix flake evaluation can see them.
- Never delete the `result` symlink; leave it for sgiath.
- Never replace Home Manager-managed files or symlinks by hand to preview a change (the next switch fails with "would
  be clobbered"); build the change or note that a rebuild is pending.
- Main NixOS/Home Manager state versions are `23.11`; do not bump casually.
- No in-repo CI or NixOS VM test suite, and do not evaluate Home Manager outputs standalone: validate homes through full
  NixOS evaluations/builds. The Stylix HM module is imported unconditionally (`homeManagerIntegration.autoImport = false`),
  so `stylix.targets.*` exist on headless hosts while Stylix itself is desktop-only.
- Module layout: `common/` is the baseline (`sgiath.enable`); `hardware/` (`gpu`, `boot`, `razer`, `dgx-spark`) is
  one-of; `roles.*` (`desktop`, `laptop`, `server`, `gaming`) are additive and push matching HM roles (host homes never
  set roles themselves); `services/` hook `services.<name>.enable`; `sites/` hook `sgiath.sites.<name>.enable`.
- Import shared module groups explicitly from `modules/{nixos,home}/default.nix` and siblings from each group's
  `default.nix`. Gate with `lib.mkIf`, never by import selection, and never branch on `networking.hostName` (host-only
  config goes in `systems/<host>/`).
- Shared modules must evaluate on `aarch64-linux`: `boot.kernelPackages` and CPU/GPU-vendor modules (`kvm-amd`) belong
  in `systems/<host>/hardware.nix` (or `dgx-spark`); gate x86-only blobs/ROCm on `pkgs.stdenv.hostPlatform.isx86_64` or
  the desktop role.
- Secrets are SOPS-encrypted in `secrets/` and decrypted via host SSH keys (`sops.secrets` runtime files only). Never
  reintroduce git-crypt, plaintext secrets in Nix/store, or distribute Ceres's build-signing private key to Vesta.
- Custom packages must be registered in `packages/default.nix`. Never use `nix-shell` shebangs in update scripts (add
  tools to `shells/default.nix`), never compute hashes before detecting a version change, and never copy
  `packages/relay-tester/update.sh`'s legacy `nix-shell` lockfile step.
- Never switch `modules/nixos/services/executor.nix` to `:latest`: an unchanged systemd unit is not restarted on switch,
  so the image would never refresh.
- Before editing canonical docs (`README.md`), read relevant active Agent Notes and implementation code; report any
  divergence before documenting behavior.

## External topology and runbooks (not visible in code)

- **DNS and public IP**: `sgiath.dev` itself (site, Matrix/Nostr well-known, WKD) is Cloudflare Workers static assets in
  the `sgiath.dev` repo, not Vesta. `sgiath.publicIPv4` (`modules/nixos/common/default.nix`) is the single Nix place to
  change after a move; public DNS records and router port forwards (UDP 4242 and 443 → Vesta:4242) are updated by hand.
- **Separate LANs**: Vesta and `kvm-vesta` sit on the office network; Ceres and `kvm-ceres` sit on the home network.
  Both use `192.168.1.0/24` separately and cannot reach each other by LAN address.
- **ISP and Turris router (IPv6 & DNS)**: PODA gives no prefix delegation, only a static `2a00:ca8:a16:35d4::/64` on
  Turris WAN via SLAAC; Turris `odhcpd` relays RA/NDP onto `lan`, so hosts take the IPv6 default route from RA (never
  pin a static `defaultGateway6`), and the router firewall is the only inbound IPv6 filter outside laptops and Hygiea.
  Turris `kresd` forwards LAN DNS to Vesta's Pi-hole (`resolver.common.forward_custom='pihole_…'`) with
  `ignore_root_key=1` because kresd DNSSEC validation turns Pi-hole's local `sgiath.dev` records into SERVFAIL; Pi-hole
  does DNSSEC with no rate limit.
- **SSH post-quantum host key pins**: Ceres, Vesta, and Hygiea are authenticated only by `ssh-mldsa44-ed25519` via
  `secrets/<host>-ssh-host.pub` (Pallas is still Ed25519). After reinstalling one, save its new
  `/etc/ssh/ssh_host_mldsa44_ed25519_key.pub` type and key fields there and switch every client, or SSH fails. Remaining
  256-bit items are tracked in `.agents/notes/proposed/architecture/2026-12-03-post-quantum-migration.md`.
- **CrazyEgg WARP posture**: enrollment (`warp-cli registration new crazyegg`) is manual. Ceres's firmware serial is a
  placeholder, so it passes posture via a client cert (`secrets/ceres.yaml`, valid until 2027-11-18); Pallas uses
  hardware serial `BY2322N27100990` in Cloudflare One's `Approved employee devices` list.
- **Nebula and JetKVM**: CA (`secrets/nebula-ca.yaml`, PGP-only) expires 2036-09; manage certs/configs with
  `scripts/nebula-{sign,mobile,jetkvm}.sh` (see script headers). Phone Vanadium (GrapheneOS) requires WebRTC IP handling
  policy = "Default public and private interfaces" for JetKVM video.
- **Installers and runbooks**: live ISO / USB key export (`nix run .#burn-iso`, `live-install`) is documented in
  `README.md`. Whole-disk disko on Pallas destroys Windows dual boot (use `systems/pallas/REINSTALL.md` or
  `live-install --keep-disks pallas`); new host SOPS recipients require `sops updatekeys` + rerunning `nixos-install`,
  not just copying ciphertext. The x86 ISO cannot boot `juno<N>` (use `systems/juno1/HANDOFF.md`). Other runbooks:
  `systems/hygiea/INSTALL.md`, `secrets/PGP-KEY-ROTATION.md`, `UPSTREAM-WORKAROUNDS.md`.
