# Upstream workarounds

The single registry of everything in this repository that patches, forks, pins,
vendors, or otherwise adapts upstream software, plus security and test
exceptions. Code comments, README sections and Agent Notes may link here; they
must not keep a second inventory.

- **Active register:** every case that exists because upstream (or the selected
  pin) is missing a fix, has an incompatible ABI/build contract, or needs an
  exception. Each record states why, the live upstream status, what the
  *selected* source contains, the removal gate, and how to validate.
- **Deliberate choices:** product/customization decisions that look like
  overrides but are not waiting on upstream. They are listed by group so they are
  not misreported as stale workarounds; they have no upstream removal gate.
- **Resolved history:** short record of verified clean cutovers.

The 2026-12-21 review of `a470f41c` covered 47 records. The follow-up
retired 11, including six for the discontinued ComfyUI setup. All five hosts
evaluated. Ceres, Pallas, Vesta, Hygiea (native aarch64) and the installer
built. The installer booted in an isolated VM. No host was switched.

Juno1 was unreachable. For the two inactive overrides affecting Juno1,
sgiath accepted identical kernel, patch list and collector derivations
plus builds of the available systems. Native Juno1 validation remains
outstanding. The other removal gates still apply.

`flake.inputs` resolved root `nixpkgs` [23bf3288](https://github.com/NixOS/nixpkgs/tree/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6),
`nixpkgs-master` [ff6e8e44](https://github.com/NixOS/nixpkgs/tree/ff6e8e44fe8aeef391ffa99cb60140ebb52831d5), `nixpkgs-ksa` `670a3617`,
`home-manager` `1292bd7a`, `sops-nix` `031cadb3`, `hyprland` `11cbc6c5`
(v0.57.2), `btc-clients` `42e933f6`,
`llm-agents` `0514d242`, `hermes-agent` `a6a70598` (v1.0.8), `hex` `26e54a83`
(v3.9.1), `prismlauncher` `4ecd732a` and `dgx-spark` `524d240f`.
Hyprland selects nixpkgs `f4a03c00`. Home Manager's input
is `aa994752`, and the host configurations use the global package set.
Snowfall is no longer an input. Re-resolve pins through the flake on every
review. Bare lock nodes can name other dependencies.

The latest **Review** in each record supersedes older pin and upstream
observations. Dates on unchanged evidence and past runtime checks are retained.
The remaining 36 records comprise 29 `required`, three `candidate`, two
`unknown`, one `unverified` and one `watch`. Mythos 5.2 reviewed all nine
security and credential-handling records. The unresolved checks concern
[Bird's upstream](#bird-unavailable-upstream-vendoring) and
[Executor's retained state](#executor-state-ownership-migration).

[Whiteboard](#whiteboard-bundled-electron) bundles Electron 43, which reaches
[end of support](https://releases.electronjs.org/schedule.json) on
**2027-01-05**, 15 days after this review. No active deadline has expired.

## Manual review

Invoke `/skill:review-upstream-workarounds` when you want fresh upstream checks.
The [project skill](.agents/skills/review-upstream-workarounds/SKILL.md) defines the
workflow. Reviews do not run automatically at session startup.

Adding or changing a workaround updates its record in the same change: stable
ID, where, why, upstream URL + status, selected-pin evidence, removal gate,
validation. Use a new ID only for a new case; never reuse an ID.

### Read-only commands

Run from the checkout root. Network access is needed for `gh`/`curl`. Evaluation
and source-only fetches may populate the Nix store for inspection, but must use
`--no-update-lock-file`; package/full-system builds remain outside the review.

```bash
# Root input revisions and store paths (name the field `source`, not `outPath`,
# or Nix coerces the whole input to a string and the rev is lost).
nix eval --impure --json --no-update-lock-file --expr \
  'let flake = builtins.getFlake ("git+file://" + toString ./.); in builtins.mapAttrs (_: input: { rev = input.rev or null; source = toString input.outPath; }) flake.inputs'

# Nested pin example
nix eval --impure --raw --no-update-lock-file --expr \
  '(builtins.getFlake ("git+file://" + toString ./.)).inputs.hyprland.inputs.nixpkgs.rev'

# What a full system selects (always go through nixosConfigurations;
# never evaluate Home Manager outputs on their own)
nix eval --raw --no-update-lock-file .#nixosConfigurations.vesta.pkgs.pihole-ftl.version
nix eval --raw --no-update-lock-file .#nixosConfigurations.ceres.config.hardware.graphics.package.version
# Fetch selected source for inspection; this does not build FTL or switch a host.
nix build --no-link --print-out-paths --no-update-lock-file .#nixosConfigurations.vesta.pkgs.pihole-ftl.src

# Upstream status
gh api repos/OWNER/REPO/pulls/N --jq '{state, merged_at, merge_commit_sha, base: .base.ref}'
gh api repos/OWNER/REPO/issues/N --jq '{state, closed_at}'
gh api repos/OWNER/REPO/releases/latest --jq '{tag_name, published_at}'
# Does PINNED contain FIX? status "ahead"/"identical" = yes; "behind"/"diverged" = no
gh api repos/OWNER/REPO/compare/FIX_SHA...PINNED_REV --jq '{status, ahead_by, behind_by}'
gh api "repos/OWNER/REPO/contents/PATH?ref=REV" --jq .content | base64 -d

# Electron support window for bundled runtimes
curl -fsSL https://releases.electronjs.org/schedule.json \
  | jq '.[] | select(.version | test("^43\\."))'
```

### Validation profiles

Full-system validation is required for any removal or change; package-only
builds supplement it and never replace it. All commands are proposals until run.

| Profile | Command |
| --- | --- |
| `ceres` | `nix build --no-link --no-update-lock-file .#nixosConfigurations.ceres.config.system.build.toplevel` |
| `pallas` | same with `pallas` |
| `vesta` | same with `vesta` |
| `juno1` | `nix eval --raw --no-update-lock-file .#nixosConfigurations.juno1.config.system.build.toplevel.drvPath`, then a native build on the authorized aarch64 builder |
| `hygiea` | Same as `juno1` with `hygiea`, built natively on Hygiea. |
| `iso` | `nix build --no-link --no-update-lock-file .#live-iso` (runtime only on disposable media/VM) |
| `desktop` | `ceres` + `pallas` |
| `all` | `ceres` + `pallas` + `vesta` + `juno1` + `iso` |

Runtime checks in records are required future checks unless the record's
**Exercised** line says otherwise. Never print or read secret values for a check.

### Status values

| Status | Meaning |
| --- | --- |
| `required` | The selected source still lacks the fix / the constraint still holds. |
| `candidate` | Evidence says the selected source no longer needs it; removal waits for an authorized change that passes the gate. |
| `unverified` | Local rationale is undocumented or unreproduced; keep until established, never remove on absence of evidence. |
| `watch` | Dated deadline; escalate to `expired` after it. |
| `expired` | Security deadline passed (e.g. EOL runtime); report on each manual review. |
| `decision` | Needs an explicit owner decision (accept or remove), not an upstream event. |
| `dormant` | Present in source but no configured system uses it; check during manual reviews, validate runtime on enablement. |
| `unknown` | The latest review's check failed; retained. |

## Active register

| ID | Kind | Status | Profile |
| --- | --- | --- | --- |
| [`sctp-module-block`](#sctp-module-block) | security mitigation | required | all |
| [`llm-agents-codex-aws-lc-openssl-shim`](#llm-agents-codex-aws-lc-openssl-shim) | temporary fix | required | all |
| [`nix-du-tests`](#nix-du-tests) | compatibility | required | ceres, pallas, vesta, juno1 |
| [`proton-vpn-metadata`](#proton-vpn-metadata) | compatibility | required | desktop |
| [`oci-cli-dateutil`](#oci-cli-dateutil) | compatibility | required | vesta |
| [`hermes-python`](#hermes-python) | compatibility | required | ceres, pallas, vesta, juno1 |
| [`modal-setuptools`](#modal-setuptools) | compatibility | required | ceres, pallas, vesta, juno1 |
| [`llama-vulkan-shaderc`](#llama-vulkan-shaderc) | compatibility | required | ceres |
| [`nostr-sqlx`](#nostr-sqlx) | compatibility | required | vesta |
| [`devenv-libgit2`](#devenv-libgit2) | compatibility | required | ceres, pallas, vesta, juno1 |
| [`btc-clients-bisq-libz`](#btc-clients-bisq-libz) | temporary fix | required | desktop |
| [`hermes-agent-node-patchelf`](#hermes-agent-node-patchelf) | temporary fix | required | vesta |
| [`cloudflare-warp-taskbar-glib-networking`](#cloudflare-warp-taskbar-glib-networking) | temporary fix | required | desktop |
| [`home-manager-antigravity-skills-dir`](#home-manager-antigravity-skills-dir) | compatibility | required | ceres, pallas, vesta, juno1 |
| [`hermes-agent-home-mode`](#hermes-agent-home-mode) | compatibility | required | vesta |
| [`snowfall-flake-utils-plus-deferred-config`](#snowfall-flake-utils-plus-deferred-config) | vendored fork | candidate | all |
| [`ksa-unmerged-nixpkgs-package`](#ksa-unmerged-nixpkgs-package) | input fork | required | ceres |
| [`bird-unavailable-upstream-vendoring`](#bird-unavailable-upstream-vendoring) | vendored source | unknown | ceres, vesta |
| [`desktop-hyprland-mesa-abi`](#desktop-hyprland-mesa-abi) | ABI | required | desktop |
| [`legacy-wlroots-session-flags`](#legacy-wlroots-session-flags) | compatibility | unverified | desktop |
| [`satty-floating-hack`](#satty-floating-hack) | compatibility | required | desktop |
| [`quickshell-store-theme-restart`](#quickshell-store-theme-restart) | compatibility | required | desktop |
| [`quickshell-hyprland-workspace-address`](#quickshell-hyprland-workspace-address) | compatibility | required | desktop |
| [`hex-model-service-selection`](#hex-model-service-selection) | temporary fix | required | desktop |
| [`gaming-gtk2-broken-allowance`](#gaming-gtk2-broken-allowance) | compatibility | required | ceres |
| [`pihole-first-run-setup-retry`](#pihole-first-run-setup-retry) | temporary fix | required | vesta |
| [`searx-json-secret-interpolation`](#searx-json-secret-interpolation) | temporary fix | required | vesta |
| [`executor-state-ownership-migration`](#executor-state-ownership-migration) | data migration | unknown | vesta |
| [`executor-registry-image-version-selection`](#executor-registry-image-version-selection) | updater constraint | required | vesta |
| [`katrain-kivy-python-api`](#katrain-kivy-python-api) | compatibility | required | ceres |
| [`katrain-chardet-major-version`](#katrain-chardet-major-version) | compatibility | required | ceres |
| [`katrain-bundled-katago-appimage`](#katrain-bundled-katago-appimage) | compatibility | required | ceres |
| [`katrain-opencl-test-exclusion`](#katrain-opencl-test-exclusion) | test exception | candidate | ceres |
| [`whiteboard-angle-runpath`](#whiteboard-angle-runpath) | compatibility | required | desktop |
| [`whiteboard-cli-desktop-environment`](#whiteboard-cli-desktop-environment) | compatibility | required | desktop |
| [`nak-network-check-disable`](#nak-network-check-disable) | test exception | required | package only (not installed) |
| [`davinci-resolve-mcp-sdk-version`](#davinci-resolve-mcp-sdk-version) | compatibility | required | ceres |
| [`t3code-nightly-trusted-networks`](#t3code-nightly-trusted-networks) | security exception | required | ceres, pallas, vesta |
| [`t3code-nightly-arm64-sea-page-size`](#t3code-nightly-arm64-sea-page-size) | compatibility | required | package only (aarch64 refused) |
| [`cross-architecture-nixos-rebuild-no-reexec`](#cross-architecture-nixos-rebuild-no-reexec) | compatibility | candidate | ceres, juno1 |
| [`burn-iso-hybrid-mbr-key-partition`](#burn-iso-hybrid-mbr-key-partition) | compatibility | required | iso |
| [`dgx-spark-nvidia-kernel-cve-2026-98432`](#dgx-spark-nvidia-kernel-cve-2026-98432) | security backport | required | juno1 |
| [`pallas-alc298-speaker-init`](#pallas-alc298-speaker-init) | missing kernel quirk | required | pallas |
| [`whiteboard-bundled-electron`](#whiteboard-bundled-electron) | security exception | watch | desktop |

### Flake inputs, overlays and vendoring

#### `nix-du-tests`

- **Why** — [nix-du 1.2.4](https://github.com/symphorien/nix-du/blob/v1.2.4/tests/common.rs) uses cli_test_dir 0.1.8 to find the program beside the integration test. Cargo 1.100 in `cdaea047` places the test in its own build directory. All 15 integration tests fail to launch the program.
- **Where** — `overlays/sgiath/default.nix` uses Cargo's `CARGO_BIN_EXE_nix-du` for the test command. The fixtures and assertions are unchanged.
- **Remove when** — the selected package locates its own executable. Build `nix-du` with its unit and integration tests and rebuild the affected hosts.

#### `proton-vpn-metadata`

- **Why** — [Proton VPN 4.22.0](https://github.com/ProtonVPN/proton-vpn-gtk-app/blob/v4.22.0/setup.py) publishes `proton-vpn-gtk-app`. The Python metadata check in `cdaea047` looks for the nixpkgs name `proton-vpn` and fails.
- **Where** — `overlays/sgiath/default.nix` sets the derivation's `pname` to match the distribution. The attribute and executable names stay the same.
- **Remove when** — the upstream package passes its metadata check. Build `proton-vpn` and the desktop hosts and check that `bin/protonvpn-app` is installed.

#### `oci-cli-dateutil`

- **Why** — [OCI CLI 3.99.1](https://github.com/oracle/oci-cli/blob/v3.99.1/setup.py) requires python-dateutil below 3. The runtime dependency check rejects 4.0.0 in `cdaea047`.
- **Where** — `overlays/sgiath/default.nix` uses [python-dateutil 2.9.0.post0](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/pkgs/development/python-modules/python-dateutil/default.nix) for the CLI, its OCI SDK and Arrow. The Hygiea watchdog uses this CLI on Vesta.
- **Remove when** — nixpkgs supplies a compatible dateutil. Build Vesta and check `oci --version` and `oci compute instance get --help` without credentials.

#### `hermes-python`

- **Why** — Hermes Agent [1.1.1](https://github.com/NousResearch/hermes-agent/blob/v1.1.1/pyproject.toml) and [1.1.2](https://github.com/NousResearch/hermes-agent/blob/v1.1.2/pyproject.toml) require httptools below 0.9 on Python 3.14 and newer. The runtime dependency check rejects 0.9.0 in nixpkgs `08188e72`. Both wheels declare version 1.0.6, and the nixpkgs metadata check looks for the derivation name `hermes-agent-unwrapped` instead of the distribution name `hermes-agent`.
- **Where** — `overlays/sgiath/default.nix` supplies [httptools 0.8.0](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/pkgs/development/python-modules/httptools/default.nix) to the llm-agents Hermes package, matches its distribution name and release version, and passes that agent to Hermes Desktop. Vesta's separate gateway package is unaffected.
- **Remove when** — the selected agent passes its dependency and metadata checks with nixpkgs httptools. Build the affected hosts and check `hermes --version` from the generated profile.

#### `modal-setuptools`

- **Why** — [Modal 1.6.2](https://github.com/modal-labs/modal-client/blob/py/v1.6.2/py/pyproject.toml) requires setuptools 83. The build tools in `cdaea047` propagate 84.2.1 before the declared build system.
- **Where** — `overlays/sgiath/default.nix` supplies setuptools 83.0.0 and its [matching reproducibility patch](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/pkgs/development/python-modules/setuptools/reproducible-wheel.patch) first in Modal's build inputs. Other packages retain the default setuptools.
- **Remove when** — nixpkgs meets the declared build requirement. Build `python3Packages.modal`, `llm-agents.hermes-agent` and the affected hosts with dependency checks enabled.

#### `llama-vulkan-shaderc`

- **Why** — [llama.cpp 1.2.0](https://github.com/ggml-org/llama.cpp/blob/v1.2.0/ggml/src/ggml-vulkan/cmake/shaderc/CMakeLists.txt) downloads Shaderc during the Vulkan build. The sandbox blocks that download. The nixpkgs recipe at `cdaea047` supplies the build tool but leaves the download enabled.
- **Where** — `overlays/sgiath/default.nix` links the Vulkan backend to the nixpkgs Shaderc library via pkg-config. Whisper and llama-server use the same backend.
- **Remove when** — nixpkgs builds the Vulkan library offline. Rebuild Ceres, check `llama-server --list-devices` and run `whisper-cli` on a short sample with Vulkan enabled.

#### `nostr-sqlx`

- **Why** — [nostr-rs-relay 0.10.0](https://github.com/scsibug/nostr-rs-relay/blob/0.10.0/Cargo.lock) uses SQLx 0.6.3. Rust 1.100 in `cdaea047` infers the never type for five discarded PostgreSQL responses, which fails the decoder trait bound.
- **Where** — `modules/nixos/services/nostr-rs-relay.nix` specifies the original unit type at those five calls in the relay's private SQLx copy. The call that returns the affected row count keeps its typed result.
- **Remove when** — the selected relay builds with the default Rust compiler. Build Vesta's configured relay with tests and rebuild Vesta.

#### `devenv-libgit2`

- **Where** — `overlays/sgiath/default.nix` selects the default libgit2 (1.9.7) only for devenv 2.4.0's Nix components.
- **Why** — [devenv in cdaea047](https://github.com/NixOS/nixpkgs/blob/cdaea047fcab9e534ffff5011e32872ec500665d/pkgs/by-name/de/devenv/package.nix) substitutes Cachix's Nix 2.35 source into [the development Nix component set](https://github.com/NixOS/nixpkgs/blob/cdaea047fcab9e534ffff5011e32872ec500665d/pkgs/tools/package-management/nix/default.nix#L235-L254). That set supplies libgit2 2.0, which lacks `git_status_foreach_ext`. The pinned [master recipe](https://github.com/NixOS/nixpkgs/blob/4b62218817f765e2df429936bfb870c226d7184d/pkgs/by-name/de/devenv/package.nix) has the same mismatch.
- **Remove when** — unmodified nixpkgs builds devenv with compatible Nix and libgit2 versions. The override stops applying when devenv moves off 2.4.0.
- **Validate** — build the terminal hosts above without the override and run `devenv version` from the resulting home package set.

#### `llm-agents-codex-aws-lc-openssl-shim`

- **Review (2026-12-21):** `required`. [The selected pin contains 24aca679](https://github.com/numtide/llm-agents.nix/compare/24aca679c9ff0dcd98e223efde63a5323b606c58...0514d242fe44cc40c30fc344e2084b05e8ec04fc) (3,042 ahead, 0 behind). The [Numtide archive](https://cache.numtide.com/ml1y21ji7n96b1dfglrq4rgg3k256f2x.narinfo) matches the unmodified Ceres Codex 0.179.0 derivation `d665pw44…`, output `ml1y21ji…` and published NAR hash. **The build gate passes, but the linkage check fails.** `readelf -d` on that executable shows `libcrypto-awslc.so.1`, `libssl.so.3` and `libcrypto.so.3`. The selected local executable `aqn0s9id…` uses only `libcrypto-awslc.so.1` and `libssl-awslc.so.1` from one AWS-LC path. Keep all three overrides.

- **Changed (2026-11-18):** the three overrides apply only while the `aws-lc` among upstream codex's `buildInputs` lacks `ENABLE_DIST_PKG_OPENSSL_SHIM=TRUE` or has a `BORINGSSL_PREFIX` flag; when llm-agents passes a shimmed, unprefixed AWS-LC, nixpkgs makes that the default, or codex drops AWS-LC, `llm-agents` is upstream's set unchanged. Evaluated against llm-agents `aca6bfb2` and root `1a08097f`: upstream codex (default AWS-LC) and a shim-only AWS-LC both select the override, the overridden codex reads as fixed, and Ceres `llm-agents.codex` (`0ah7ssqx…-codex-0.169.1.drv`) and `llm-agents.t3code` (`7xv3b701…-t3code-0.1.10.drv`) are unchanged.

- **Where:** `overlays/sgiath/default.nix` (`llm-agents`: `codex` is called with `aws-lc.override { withOpenSSLShim = true; symbolPrefix = null; }`; `t3code` is overridden with that `codex`, and `t3code-desktop` with that `t3code`). `modules/home/agents/codex.nix` uses `llm-agents.codex`; `packages/t3code-nightly` and `packages/t3code-nightly-desktop` put `llm-agents.t3code.providerPackages` on `PATH`.
- **Why:** The original Codex recipe omitted OpenSSL. The `openssl-sys` build needs `openssl.pc`, which nixpkgs AWS-LC supplies only with `withOpenSSLShim`. Its bindgen step also rejects the default `AWS_LC` symbol prefix. The override enables the shim and clears the prefix to use one set of crypto libraries. T3 and its desktop package need the same override because their provider lists capture Codex from the upstream package scope.
- **Upstream:** [24aca679](https://github.com/numtide/llm-agents.nix/commit/24aca679c9ff0dcd98e223efde63a5323b606c58) restored OpenSSL. [Selected and live 0514d242](https://github.com/numtide/llm-agents.nix/blob/0514d242fe44cc40c30fc344e2084b05e8ec04fc/packages/codex/package.nix#L128-L144) now list both libraries.
- **Selected pin:** With root [23bf3288](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/pkgs/by-name/aw/aws-lc/package.nix#L20-L22), the unmodified inputs are OpenSSL 3.5.9 and prefixed AWS-LC 5.15.0 with the shim off. The guard still selects unprefixed AWS-LC with the shim on. T3's provider list includes that Codex derivation `ciqysn3r…`.
- **Remove when:** the selected llm-agents codex builds against root nixpkgs without it (it lists OpenSSL again, or passes a shimmed AWS-LC itself), or nixpkgs AWS-LC installs an unprefixed `openssl.pc` by default. The guard switches the override off for a shimmed, unprefixed AWS-LC; delete the whole `llm-agents` attr then. If codex lists OpenSSL while keeping the prefixed AWS-LC, the guard still applies the shim, so check that case by hand.
- **Validate:** `all`; also `nix build --no-link --no-update-lock-file .#nixosConfigurations.ceres.pkgs.llm-agents.codex` (install check runs `codex --version`); `ldd` on `libexec/codex/bin/codex` resolves `libcrypto-awslc` and `libssl-awslc` from one AWS-LC store path and no OpenSSL. Neither the nightly T3 CLI nor desktop derivation, nor either system closure, references the unfixed Codex. Runtime: `codex exec` completes a prompt.
- **Exercised (2026-11-10):** before the change the Ceres build (`8ap9irgx…-codex-0.167.0.drv`) failed in `openssl-sys` (`openssl.pc` not found; `PKG_CONFIG_PATH` held only `aws-lc-5.12.0-dev` for crypto). With `withOpenSSLShim = true` alone (`1c8rhy2l…-codex-0.167.0.drv`) it failed with the prefixed-symbols panic. After the change Ceres `llm-agents.codex` is `3r9hn920…-codex-0.167.0.drv`, the only Codex derivation in `llm-agents.t3code` (`zcfiwmsg…`). `codex --version` reports `codex-cli 0.167.0`; `ldd` resolves `libcrypto-awslc.so.1`, `libssl-awslc.so.1`, `libsqlite3`, `libonig` and `libzstd` from the store with no OpenSSL and no missing libraries. A live model prompt was not run.

#### `btc-clients-bisq-libz`

- **Review (2026-12-21):** `required`. Ceres and Pallas select Bisq 1.10.13. The [selected and live recipe 42e933f6](https://github.com/emmanuelrosa/btc-clients-nix/blob/42e933f66fba57c1285d029a469c6e204d7321ff/pkgs/bisq/default.nix#L21-L25) still accepts `libz` and [uses it for Tor](https://github.com/emmanuelrosa/btc-clients-nix/blob/42e933f66fba57c1285d029a469c6e204d7321ff/pkgs/bisq/default.nix#L151). [Root 23bf3288](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/pkgs/top-level/aliases.nix#L1649) throws on `libz`. Its `bisq1` is still 1.10.10 and [#594509](https://github.com/NixOS/nixpkgs/pull/594509) remains open.

- **Where:** `modules/home/programs/bitcoin.nix` (`bisq`: overrides `inputs.btc-clients.packages.${system}.bisq` with `{ libz = pkgs.zlib; }` while `bisq.override` accepts `libz`; otherwise returns the upstream package unchanged). Enabled via `sgiath.programs.bitcoin.enable` on desktop hosts (`ceres`, `pallas`).
- **Why:** `btc-clients` follows root nixpkgs, where the `libz` alias now throws. Bisq copies `libz.so.1` into the bundled Tor sandbox and retains the store reference in its launcher. The override supplies it from zlib.
- **Upstream:** Nixpkgs [#597089](https://github.com/NixOS/nixpkgs/pull/597089) removed `libz`. The [Tor sandbox](https://github.com/emmanuelrosa/btc-clients-nix/blob/42e933f66fba57c1285d029a469c6e204d7321ff/pkgs/bisq/default.nix#L149-L152) still depends on `libz.so.1`.
- **Selected pin:** Root `23bf3288` provides zlib 1.4. `btc-clients` `42e933f6` selects [Bisq 1.10.13](https://github.com/bisq-network/bisq/releases/tag/v1.10.13).
- **Remove when:** `inputs.btc-clients` replaces `libz` with `zlib` in `pkgs/bisq/default.nix` (the guard then passes the upstream package through unchanged), or `modules/home/programs/bitcoin.nix` moves to a current nixpkgs `bisq1`. Remove the `bisqPkg`/`bisq` override binding from `modules/home/programs/bitcoin.nix`.
- **Validate:** `desktop` (`ceres` + `pallas`); unpack the replacement package's bundled Tor archive (e.g., `lib/tor-*.jar` → `tor.zip` for `btc-clients` `bisq-desktop`, or the equivalent Tor archive if switching to nixpkgs `bisq1`) and run `LD_BIND_NOW=1 LD_LIBRARY_PATH=<dir> <dir>/tor --version`. Runtime: launch Bisq and confirm Tor bootstraps.
- **Exercised (2026-12-09):** before the override, `pallas` evaluation failed on `bisq-desktop-1.10.12` with `'libz' has been removed`. After adding the guarded override, both full `pallas` (`wrzs896n…-nixos-system-pallas-27.05.20261206.f13cc22`) and `ceres` (`1mv0m1jx…-nixos-system-ceres-27.05.20261206.f13cc22`) toplevels built cleanly, both closures contain `fp9fdc7x…-bisq-desktop-1.10.12`, and unpacking `tor-1.0.1.jar` → `tor.zip` and running `LD_BIND_NOW=1 LD_LIBRARY_PATH=<dir> <dir>/tor --version` succeeded (`Tor version 0.4.9.16`, `Zlib 1.4`). Guard passthrough was verified for a mock `zlib`-only `callPackage` and a non-overridable attrset. Live `bisq-desktop` launch and host activation were not run.

#### `hermes-agent-node-patchelf`

- **Review (2026-12-25)** — [Hermes v1.1.1](https://github.com/NousResearch/hermes-agent/blob/4f19896848cf7d09d934ec99c12f1c2e6c7de6ec/nix/pm-packages.nix#L55-L69) still applies #672 unconditionally. The patch fails on patchelf 0.15.2, which predates the regression, and on 0.19.3 in `cdaea047`, which already contains the fix.
- **Where** — `overlays/sgiath/default.nix` uses the nixpkgs patchelf for Hermes PM artifacts below 0.18 and from 0.19.3 onward. Versions in between retain Hermes' backport.
- **Upstream:** [NixOS/patchelf #674](https://github.com/NixOS/patchelf/issues/674) describes the interpreter and RPATH problem. [#672](https://github.com/NixOS/patchelf/pull/672) merged as `3e996dbe` and shipped in 0.19.3.
- **Remove when:** the selected Hermes applies its patchelf patch only to versions that need it (or drops it once the selected patchelf includes the fix). Then remove the whole `hermes-agent` attr and confirm `node --version` from `.#nixosConfigurations.vesta.config.services.hermes-agent.package.hermesNpmLib.nodejs` runs.
- **Validate:** `vesta`; `nix build --no-link .#nixosConfigurations.vesta.config.services.hermes-agent.package` (the TUI build runs npm on the patched node); `node --version` from `hermesNpmLib.nodejs` runs, and `readelf -lW` on its `bin/node` shows `DYNAMIC` inside a RW `LOAD` that no other `LOAD` overlaps. No derivation in the service closure references the #672-patched patchelf. Runtime: `hermes-dashboard` serves the TUI (`HERMES_DASHBOARD_TUI=1`).
- **Exercised (2026-11-09):** before the change the Vesta build failed in `hcs1ifln…-patchelf-0.15.2.drv` (Hermes' patched patchelf) with 4 of 6 hunks rejected. After the change the service package evaluates to `18blj8mx…-hermes-agent-0.0.0.drv`; its PM artifacts in the closure (`bsfx12fz…-node-26.12.1.drv`, `agr6grr7…-ffmpeg-9.0.1.drv`, `w84xr745…-ripgrep-15.2.0.drv`) take the root `patchelf-0.15.2` (`vqds8qd1…`, no patches) plus `auto-patchelf-hook`, and nothing in the closure references `hcs1ifln…` or the #672 patch. `hermesNpmLib.nodejs` is `r7caqnh0…-nodejs-26-npm-12.drv`. The service package (including its TUI/web builds) and full Vesta toplevel built. The adapter runs `node --version` as `v26.12.1`; ELF64 program-header inspection confirms `DYNAMIC` lies in a writable `LOAD` and the `LOAD` virtual-memory intervals do not overlap. The live dashboard TUI was not started; no activation was requested.
- **Exercised (2026-10-23):** without the override `hermes-tui` (i9wi8laf) failed with `Segmentation fault (core dumped) npm config set offline true`, and the pinned node segfaulted on `--version`. Patching the pristine tarball by hand with only the patchelf version or order changed: interpreter then RPATH segfaults with 0.18.0-unstable and 0.19.2 and runs with 0.15.2 and patchelf master 3e996dbe; RPATH then interpreter, or either change alone, runs with 0.19.2. With the override node runs `--version`, npm 12.0.2 runs on it, `DYNAMIC` sits in a one-page RW `LOAD` at `0x3ff000` ending where the next `LOAD` starts, the Hermes service package builds (TUI, web, wrapper), `hermes --version` runs on `HERMES_NODE`, and the full Vesta toplevel builds. The pinned uv, ffmpeg and ripgrep run without the override. The dashboard TUI wasn't started on Vesta.
- **Superseded review (2026-11-06):** `candidate`. Full Vesta selects Hermes input `2bd378ed` (`v0.23.0`), whose [pm-packages.nix](https://github.com/NousResearch/hermes-agent/blob/2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19/nix/pm-packages.nix#L55-L88) already backports [patchelf #672](https://github.com/NixOS/patchelf/pull/672) (`59acc3d9`, merged as `3e996dbe`) and puts that patched patchelf first in upstream Node inputs. Live Hermes main `b2e4ded5` retains it. The selected Node `26.12.1` derivation has local patchelf `0.15.5` followed by upstream patched `0.19.2`; derivation inspection confirms the latter contains `patchelf-fix-executable-header-load-overlap.patch`. Root `1d060086` still selects plain `0.19.2`, which compares behind the merge by 2 commits. Latest patchelf [0.19.3](https://github.com/NixOS/patchelf/releases/tag/0.19.3) contains the fix (ahead 21, behind 0), but that release is not selected. Upstream's backport makes the old local pin redundant in source; removing it still needs the unoverridden `node --version`, non-overlapping ELF mapping, Vesta build and dashboard TUI runtime checks. The evaluated Hermes wrapper reports version `0.0.0` because its Nix input metadata is not passed as a version; do not confuse that with its resolved input tag.

#### `snowfall-flake-utils-plus-deferred-config`

- **Review (2026-12-21):** `candidate`. `a470f41c` uses `nixpkgs.lib.nixosSystem` directly. Neither Snowfall nor the vendored fork is selected. All five host derivations evaluate with `self` and `nixpkgs` registry entries. [Upstream 5589d548](https://github.com/gytis-ivaskevicius/flake-utils-plus/blob/5589d54847c8e6a000d6312e58920fd5e611f159/README.md#L41) still excludes host-level `nixpkgs.config` after [#163](https://github.com/gytis-ivaskevicius/flake-utils-plus/pull/163) and [#164](https://github.com/gytis-ivaskevicius/flake-utils-plus/pull/164). The [migration decision](.agents/notes/implemented/architecture/2026-12-04-plain-nixos-flake.md) leaves Phase C open. Ceres, Pallas, Vesta, Hygiea and the ISO built. Native Juno1, activation and post-switch checks are outstanding.

- **Where:** previously `flake.nix` (`flake-utils-plus-fixed` input; `snowfall-lib.inputs.flake-utils-plus.follows`) and `vendor/flake-utils-plus-fixed/` (removed; replaced by plain `mkHost` in `flake.nix`).
- **Why:** upstream `mkFlake` pre-evaluated `hostConfig` and forced `nixpkgs.config = mkForce {}`, and the merged #163/#164 fix still injects `nixpkgs.pkgs`, breaking host-level `nixpkgs.config` on Ceres (`gaming/role.nix` GTK2 handler) and Juno1 (`dgx-spark` CUDA config).
- **Upstream:** [flake-utils-plus#162](https://github.com/gytis-ivaskevicius/flake-utils-plus/issues/162) closed by #163/#164 with host `nixpkgs.config` explicitly unsupported; Snowfall `6ee3542c` ([snowfallorg/lib#173](https://github.com/snowfallorg/lib/issues/173), [snowfallorg/lib#192](https://github.com/snowfallorg/lib/issues/192)) remains unmaintained.
- **Remove when:** plain `nixpkgs.lib.nixosSystem` rollout passes the `all` validation profile (including native Juno1 aarch64 build) and post-switch runtime checks (`nix registry list`, `NIX_PATH`, no stale `/etc/nix/inputs`, representative overlaid packages).
- **Validate:** `all`; runtime (VM/host): Nix registry, input symlinks, `NIX_PATH`, representative overlaid packages.
- **Origin:** 26bbf25b (2026-08-09).

#### `ksa-unmerged-nixpkgs-package`

- **Review (2026-12-21):** `required`. [Nixpkgs #492242](https://github.com/NixOS/nixpkgs/pull/492242) remains open. Its head equals [the selected fork 670a3617](https://github.com/Leha44581/nixpkgs/blob/670a36178e0aac8fc085f133ae6470f47c021686/pkgs/by-name/ks/ksa/package.nix). Ceres installs KSA 2026.5.7.4397. [Root 23bf3288](https://github.com/NixOS/nixpkgs/tree/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/pkgs/by-name/ks) has no `ksa` attribute. Pallas does not install it.

- **Where:** `flake.nix` (`nixpkgs-ksa`), `overlays/sgiath/default.nix` (`pkgs-ksa`, `ksa`), consumer `modules/home/gaming/role.nix`.
- **Why:** Kitten Space Agency is not in root nixpkgs; the fork branch packages 2026.5.7.4397.
- **Upstream:** [NixOS/nixpkgs#492242](https://github.com/NixOS/nixpkgs/pull/492242) open, unmerged; head equals the pinned 670a3617.
- **Remove when:** root nixpkgs has `ksa` at the needed version with equivalent runtime deps; remove input, import and overlay attr together. Keep it gaming-only (not on Pallas).
- **Validate:** `ceres` plus `.#nixosConfigurations.ceres.pkgs.ksa`; runtime: game reaches playable state.

#### `bird-unavailable-upstream-vendoring`

- **Review (2026-12-21):** `unknown`. The [original API](https://api.github.com/repos/steipete/bird) and [repository](https://github.com/steipete/bird) still return 404. The four agent hosts select vendored Bird 0.8.0. [Oceanswave 90ead61c](https://github.com/Oceanswave/bird/tree/90ead61c96d1794dfa7a4563f66f04cbaffd263f) and the [deprecated npm distribution](https://registry.npmjs.org/@steipete/bird/0.8.0) use sweet-cookie 0.1.0. The [0.7.1 fork 978d1779](https://github.com/transitive-bullshit/bird/tree/978d17794d8b7888d153f6d8f838327ed4951009) lacks the local native Chromium reader and follow commands. None establishes CLI and cookie-source equivalence. No credentials were accessed.

- **Where:** `vendor/bird/`, `packages/bird/default.nix` (builds from `vendor/bird`).
- **Why:** upstream is unreachable; the vendored 0.8.0 tree is also locally modified (native Linux Chromium cookie source, dependency refresh, e.g. d9fce644).
- **Upstream:** [steipete/bird](https://github.com/steipete/bird) returned HTTP 404 from the API and the web (deleted vs private unknown).
- **Remove when:** a fetchable immutable upstream preserves all current CLI behavior and the native open-Chromium cookie reading (see deliberate group `bird-product`). Compare against the local tree, not the version string.
- **Validate:** `ceres`, `vesta` plus `pkgs.sgiath.bird`; runtime: `bird --help`; an authenticated read only with explicit authorization, never printing credentials.

### Desktop and graphics

#### `cloudflare-warp-taskbar-glib-networking`

- **Review (2026-12-21):** `required`. Ceres and Pallas select WARP 2026.8.2115.0. [Root 23bf3288](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/pkgs/by-name/cl/cloudflare-warp/package.nix#L160) and [master ff6e8e44](https://github.com/NixOS/nixpkgs/blob/ff6e8e44fe8aeef391ffa99cb60140ebb52831d5/pkgs/by-name/cl/cloudflare-warp/package.nix#L160) only wrap the taskbar with `LD_LIBRARY_PATH`. The existing selected wrapper adds glib-networking 2.90.0, gsettings-desktop-schemas 51.0 and GTK 3.24.52. Both additions are still needed.

- **Where:** `overlays/sgiath/default.nix` (`cloudflare-warp`: inside `overrideAttrs`, on Linux GUI builds where `warp-taskbar` is not already wrapped with `glib-networking` and `gsettings-desktop-schemas` — manually in `postInstall` or via automatic `wrapGAppsHook3` — appends `wrapProgram $out/bin/warp-taskbar` with `--prefix GIO_EXTRA_MODULES` and `--prefix XDG_DATA_DIRS` for `gsettings-desktop-schemas` and `gtk3` schemas; headless and Darwin builds and `warp-svc`/`warp-cli` remain untouched). `services.cloudflare-warp.package` defaults to it; Ceres and Pallas enable WARP (`sgiath.work.crazyegg.warp.enable`).
- **Why:** when WARP detects a captive portal, `warp-taskbar` opens it in its own GTK3 + WebKitGTK window (`[CaptivePortalWindow]` in the journal). Because nixpkgs omits `wrapGAppsHook3` and `glib-networking`: (1) GIO had no TLS backend so HTTPS portal pages showed "TLS support is not available", and (2) `gsettings-desktop-schemas` was absent from `XDG_DATA_DIRS`, so on Wayland `gdk_screen_get_resolution()` returned `-1.0` and WebKitGTK 2.54 computed `window.devicePixelRatio = -1/96` (`-0.0104167`) and negative `window.innerWidth`, collapsing responsive portal pages (e.g. Aena/ZooxWiFi) into a 0 px centered column.
- **Selected pin:** The existing Ceres wrapper sets `GIO_EXTRA_MODULES` for glib-networking and `XDG_DATA_DIRS` for GTK and GSettings. Its dependencies include WebKitGTK 2.54.3 and libsoup 3.8.1.
- **Remove when:** the selected package wraps `warp-taskbar` with both `glib-networking` (`GIO_EXTRA_MODULES`) and GSettings schemas (`XDG_DATA_DIRS`, e.g. via `wrapGAppsHook3`). Delete the overlay attr once upstream covers both.
- **Validate:** `desktop` (Ceres and Pallas); `bin/warp-taskbar` of `.#nixosConfigurations.{ceres,pallas}.config.services.cloudflare-warp.package` prefixes `glib-networking` onto `GIO_EXTRA_MODULES` and `gsettings-desktop-schemas` + `gtk3` schemas onto `XDG_DATA_DIRS`, while `warp-svc` and `warp-cli` keep their upstream shell wrappers and `cloudflare-warp.override { headless = true; }` is unchanged. Runtime on `pallas`: the running `warp-taskbar`'s `/proc/<pid>/environ` holds both paths, `Gio.TlsBackend.get_default().supports_tls()` is true, `gdk_screen_get_resolution()` returns `96.0`, WebKitGTK reports `window.devicePixelRatio == 1` on Wayland, and the Aena captive portal renders normally.
- **Exercised (2026-12-11, 2026-12-12):** on 2026-12-11, before adding `glib-networking`, `GIO_EXTRA_MODULES` (gvfs, dconf) gave `supports_tls() == False`; adding `glib-networking` 2.90.0 gave `True`. On 2026-12-12, on Wayland without `gsettings-desktop-schemas` in `XDG_DATA_DIRS`, `gdk_screen_get_resolution()` returned `-1.0`, WebKitGTK computed `dpr = -0.010416666977107525`, `innerWidth = -150336`, and the captured Aena/ZooxWiFi portal collapsed to `#caixabaixo` width `0px`. With `gsettings-desktop-schemas` on `XDG_DATA_DIRS`, `gdk_screen_get_resolution()` returned `96.0`, `dpr = 1`, `innerWidth = 2368`, and `#caixabaixo` width `737px`.

#### `desktop-hyprland-mesa-abi`

- **Review (2026-12-21):** `required`. Ceres and Pallas use [Hyprland v0.57.2 (11cbc6c5)](https://github.com/hyprwm/Hyprland/tree/11cbc6c577b84ffb1edf4df3fc5b6128c3ae6947) with Mesa 26.2.6 for both architectures from [f4a03c00](https://github.com/NixOS/nixpkgs/tree/f4a03c008967841f2a0b3cb7c436fc6fc31671f6). The compositor and [portal 85450448](https://github.com/hyprwm/xdg-desktop-portal-hyprland/tree/85450448ea40a54ec4f10bd607e68019d8f5cc41) use glibc 2.44-57. [Root 23bf3288](https://github.com/NixOS/nixpkgs/tree/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6) provides Mesa 26.3.2 and glibc 2.44-79. The glibc paths now differ as well. This establishes a package mismatch. The current effect on acceleration, capture and 32-bit games is untested.

- **Where:** `modules/nixos/desktop/wayland.nix` (`hardware.graphics.package`/`package32` from `inputs.hyprland.inputs.nixpkgs`); enabled by `modules/nixos/hardware/gpu.nix`. README "Desktop graphics" explains the failure.
- **Why:** root Mesa can require a newer glibc than the pinned compositor loads, causing `Cannot open backend: no allocator available` (5299bbf2). Evaluated 2026-10-10: selected Mesa 26.1.5 with Hyprland's glibc 2.42 vs root Mesa 26.2.4 / glibc 2.44.
- **Upstream:** [Hyprland on NixOS (0.54)](https://wiki.hypr.land/0.54.0/Nix/Hyprland-on-NixOS/) still recommends Mesa from Hyprland's nixpkgs. [hyprwm/Hyprland#5148](https://github.com/hyprwm/Hyprland/issues/5148) is closed (2024-03-17), not proof for the current pins.
- **Remove when:** compositor, portal and 64/32-bit Mesa share a coherent package universe (e.g. Hyprland follows root nixpkgs, or its nixpkgs equals root) and the session runs without the override.
- **Validate:** `desktop`; runtime: running Hyprland and `/run/opengl-driver` paths, no loader/GLIBC errors in journal, accelerated rendering, screen sharing; on Ceres a 32-bit Steam/Proton game.

#### `legacy-wlroots-session-flags`

- **Review (2026-12-21):** `unverified`. The Ceres derivation graph contains [Gamescope 3.17.1 and wlroots 0.20.3](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/pkgs/by-name/ga/gamescope/package.nix#L161-L164). Pallas's graph contains neither. The existing Ceres executable links `libwlroots-0.20.so` and calls [wlr_headless_add_output](https://github.com/ValveSoftware/gamescope/blob/1058731efb46f634d3cec0b354aa2d40ad85b5df/src/wlserver.cpp#L2056). That path reaches [the cursor flag](https://gitlab.freedesktop.org/wlroots/wlroots/-/blob/4748d7d6088bf598e8f0858f128b9d2c99f3f6e0/types/output/output.c#L376). The library also reads [the renderer flag](https://gitlab.freedesktop.org/wlroots/wlroots/-/blob/4748d7d6088bf598e8f0858f128b9d2c99f3f6e0/render/egl.c#L331) in its EGL software path. Whether either is necessary remains unverified on AMD and NVIDIA.

- **Where:** `modules/nixos/desktop/wayland.nix` (`WLR_RENDERER_ALLOW_SOFTWARE`, `WLR_NO_HARDWARE_CURSORS`).
- **Why:** These session variables allow software rendering and force software cursors in wlroots. The original failure is undocumented.
- **Upstream:** Both desktops export both flags. Neither [selected Hyprland 11cbc6c5](https://github.com/hyprwm/Hyprland/tree/11cbc6c577b84ffb1edf4df3fc5b6128c3ae6947/src) nor [live 9c78b84e](https://github.com/hyprwm/Hyprland/tree/9c78b84e74d768ab96da086ee959a875d1803374/src) reads them. [wlroots e83739d4](https://gitlab.freedesktop.org/wlroots/wlroots/-/tree/e83739d44a19a9a02a060ba31aeb2d850bf327c8) retains both reads.
- **Remove when:** actual session consumers are inventoried and cursors/rendering work without each flag on AMD and NVIDIA.
- **Validate:** `desktop`; runtime: login, cursor movement and capture, monitor hotplug, wlroots-based apps.

#### `satty-floating-hack`

- **Review (2026-12-21):** `required`. Both desktops use [0.22.0 (9f99065e)](https://github.com/Satty-org/Satty/blob/9f99065e4177820e965f5475503e5c3bdbd74e6a/cli/src/command_line.rs#L36-L39). The selected source, [0.23.0](https://github.com/Satty-org/Satty/blob/v0.23.0/cli/src/command_line.rs#L54-L57) and [live 6a110fda](https://github.com/Satty-org/Satty/blob/6a110fda4ba2bbf3a54e7a1d78dd20c8023e2fac/cli/src/command_line.rs#L54-L57) still provide `--floating-hack`. The window rule alone remains untested for both region and monitor captures.

- **Where:** `modules/home/desktop/hyprland/screenshot.nix` (`--floating-hack` plus window rule for `com.gabm.satty`).
- **Why:** Satty needs compositor-specific help to open as a floating window.
- **Remove when:** the window rule alone floats Satty for both region and monitor flows.
- **Validate:** `desktop`; runtime: SUPER+S and SUPER+SHIFT+S, annotate, save, copy.

#### `quickshell-store-theme-restart`

- **Review (2026-12-21):** `required`. [Quickshell 0.3.2 (4f508be5)](https://github.com/quickshell-mirror/quickshell/blob/4f508be500dea6e5732cc3d50382a0048b17e7b1/src/io/fileview.cpp#L494-L546) and [live 9b0f339b](https://github.com/quickshell-mirror/quickshell/blob/9b0f339b19057f4731bf3b48293307d7ef241671/src/io/fileview.cpp#L494-L546) watch the file and its parent. The directory handler only signals if the watched path has dropped out of the file list. Replacing the symlink while the old target exists leaves the watcher on that target. Ceres restarts on a theme change. Pallas also restarts on a packaged QML change.

- **Where:** `modules/home/desktop/quickshell.nix` (`X-Restart-Triggers`), `modules/home/desktop/quickshell/config/Theme.qml`.
- **Why:** The theme is a symlink into an immutable generation. The old file survives the switch, so the existing watcher can miss the new theme.
- **Remove when:** the selected watcher picks up an atomic symlink replacement in live and packaged modes.
- **Validate:** `desktop`; runtime: change theme in a disposable branch, switch, verify colors/fonts/wallpaper update without losing app windows.
- **Exercised (2026-12-21):** Two isolated offscreen runs used the selected binary and the repository's `Theme.qml` in disposable live and packaged layouts. Both atomic rename and [Home Manager’s ln -sfn replacement](https://github.com/nix-community/home-manager/blob/1292bd7ad19090ec8257dbbc5ad5eda19e065f0a/modules/files.nix#L332-L347) left the old color, font size and terminal visible for all 11 samples over 2.2 seconds. A direct edit reloaded. Writing to the old scratch target after replacement caused the new values to appear. No real home files or desktop sessions were changed.

#### `quickshell-hyprland-workspace-address`

- **Review (2026-11-15):** `required`. The defect is unchanged: selected Quickshell [4f508be5 activate()](https://github.com/quickshell-mirror/quickshell/blob/4f508be500dea6e5732cc3d50382a0048b17e7b1/src/wayland/hyprland/ipc/workspace.cpp#L165) dispatches the display name and both events resolve by name; [live master 9b0f339b](https://github.com/quickshell-mirror/quickshell/blob/9b0f339b19057f4731bf3b48293307d7ef241671/src/wayland/hyprland/ipc/connection.cpp) retains them. Selected Hyprland [0.57.2/11cbc6c5](https://github.com/hyprwm/Hyprland/blob/11cbc6c577b84ffb1edf4df3fc5b6128c3ae6947/src/desktop/state/FocusState.cpp#L283-L287) still emits workspace addresses. Retain the patch; no new runtime evidence supersedes November 1.

- **Where:** `packages/quickshell/default.nix` (`overrideAttrs` under the multimedia wrapper), `packages/quickshell/hyprland-workspace-address.patch`.
- **Why:** Hyprland 0.57 separates a workspace's address from its display name: workspace 8 has address `8` and name `firefox`. Quickshell's `HyprlandWorkspace.activate()` dispatches the name, which Hyprland resolves to a new workspace with address `firefox`. `focusedmon` and `openwindow` carry the address, but Quickshell looks it up among names, so a named workspace loses its focus state after a monitor change and a new window on it has a null workspace. The patch dispatches the same selector as Hyprland's `Workspace::selector()` and looks both events up by address. QML can't repair the built-in `HyprlandToplevel.workspace`, so the fix is in the package. It rebuilds Quickshell instead of using the binary cache.
- **Not changed:** `movewindowv2`, `createworkspacev2` and `j/clients` still match on the name; moved windows and startup pass with distinct names, and duplicate names are untested. Selected 0.3.2 ignores `changeworkspaceid`, so `activate()` uses the old address after an id change until Quickshell restarts; master handles that event.
- **Upstream:** [quickshell-mirror/quickshell#1119](https://github.com/quickshell-mirror/quickshell/issues/1119) (closed 2026-09-21) added address tracking. No issue or PR for these three defects (searched 2026-11-01). Master 9b0f339b has the same `activate()`, `focusedmon` and `openwindow` code.
- **Selected pin:** Root `23bf3288`, Quickshell v0.3.2 and Hyprland v0.57.2. [focusedmon](https://github.com/quickshell-mirror/quickshell/blob/4f508be500dea6e5732cc3d50382a0048b17e7b1/src/wayland/hyprland/ipc/connection.cpp#L403-L410) and [openwindow](https://github.com/quickshell-mirror/quickshell/blob/4f508be500dea6e5732cc3d50382a0048b17e7b1/src/wayland/hyprland/ipc/connection.cpp#L471-L479) still look up names. Both the selected compositor and [live 9c78b84e](https://github.com/hyprwm/Hyprland/blob/9c78b84e74d768ab96da086ee959a875d1803374/src/desktop/state/FocusState.cpp) send addresses. The local patch applies cleanly in a dry run.
- **Remove when:** the selected Quickshell's `activate()` dispatches an address-based selector and both events resolve by address. Remove the patch and `overrideAttrs`; keep the multimedia wrapper. A patch that no longer applies fails the build and means this review is due.
- **Validate:** `desktop`; `nix build --no-link --no-update-lock-file .#quickshell`. Runtime: activating a renamed workspace selects its numeric address and creates no workspace; after a monitor focus round trip the renamed workspace stays focused; a new window on it reports that workspace.
- **Exercised (2026-11-01):** against live Hyprland 0.57.0, production `rail/Workspaces.qml` under unpatched Quickshell failed all three checks (selected address `firefox`, highlight false, workspace null); moved-window, scratchpad, unnamed-click and rail checks passed. All seven pass on the patched package with no workspace left behind. Full Ceres and Pallas system builds passed. Activated Ceres and verified its installed service runs the patched executable; rails, ignored-output behavior and launcher open/close on both configured monitors passed. Returned to Noctalia after testing; Pallas was not activated.

#### `hex-model-service-selection`

- **Review (2026-12-21):** `required`. On both desktops Hex 3.9.1 installs `whisper_large_v3_turbo --language en` through the override. [Selected 26e54a83](https://github.com/anomalyco/hex/blob/26e54a836bad1398b825bccd436b67eb573004b5/nix/hm-module.nix#L31) and [live 83ea1406](https://github.com/anomalyco/hex/blob/83ea1406c13104d29f321ea6aa04158beb135288/nix/hm-module.nix#L31) still run a bare `model install` before the settings activation.

- **Where:** `modules/home/desktop/hex.nix` (`systemd.user.services.hex-model.Service.ExecStart` forced to `hex model install <model> --language <language>` from `programs.hex.model` and `programs.hex.language`).
- **Why:** upstream's `hex-install-model` runs a bare `hex model install`, which reads the model from settings. The `hex-model` service starts during `reloadSystemd`, but `home.activation.hexSettings` applies `programs.hex.model` only after it, so a first install with no settings file downloads Hex's default Parakeet Unified English (731 MB) instead of the declared model. The override names the model and language, so ordering no longer matters. It drops upstream's two-minute wait for `network-online.target`; `Restart=on-failure` with `RestartSec=60` stays, so a login without network retries.
- **Upstream:** [The selected module](https://github.com/anomalyco/hex/blob/26e54a836bad1398b825bccd436b67eb573004b5/nix/hm-module.nix#L117-L122) still schedules `hexSettings` after `reloadSystemd`.
- **Remove when:** the selected module's generated `hex-model` command requests the declared model on an empty support directory, or applies settings before the service starts. Remove the `ExecStart` override and the `inherit` entries only it uses.
- **Validate:** `desktop`; evaluate `home-manager.users.sgiath.systemd.user.services.hex-model.Service.ExecStart` through `nixosConfigurations.ceres`, then run it with an empty `HEX_APPLICATION_SUPPORT_DIR` and a blocked `HTTPS_PROXY`: it must print `Installing Whisper large-v3-turbo` and exit non-zero. Runtime: on a first activation `hex-model` installs that model and `hex model status` reports it installed.
- **Exercised (2026-10-31):** with an empty support directory and a proxy on `127.0.0.1:9`, upstream's generated `hex-install-model` printed `Installing Parakeet Unified English (731 MB)`; the evaluated Ceres command printed `Installing Whisper large-v3-turbo` and failed at the proxy with a non-zero exit, which is what `Restart=on-failure` retries. No model was downloaded and the unit was not activated.

### Gaming (Ceres)

#### `gaming-gtk2-broken-allowance`

- **Review (2026-12-21):** `required`. Ceres still warns about [GTK2 2.24.33 on 23bf3288](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/pkgs/by-name/gt/gtk2/package.nix#L178-L184). Derivation references lead from Prism Launcher `4ecd732a` through Zulu 8.0.514 to `gtk+`. Both [selected Zulu](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/pkgs/development/compilers/zulu/common.nix#L41-L49) and [master ff6e8e44](https://github.com/NixOS/nixpkgs/blob/ff6e8e44fe8aeef391ffa99cb60140ebb52831d5/pkgs/development/compilers/zulu/common.nix#L41-L49) add GTK2 for GTK-enabled JDKs below 17. Lutris still omits GTK2.

- **Checked (2026-11-18):** root `1a08097f` Lutris no longer lists `gtk2` (only `gtk3`/`gtk4`); without the handler Ceres evaluation now stops on `gtk+-2.24.33` through `prismlauncher-12.0-unstable-2026-11-16` -> `zulu-ca-jdk-8.0.492`. `zulu8` is the only remaining consumer. The handler only warns while something evaluates GTK2, so a Ceres evaluation without the GTK2 warning means it is removable. Building Prism's `zulu8` with `gtkSupport = false` would remove the need, at the cost of the GTK look and feel in AWT/Swing windows; that is an owner decision, not made here.

- **Where:** `modules/nixos/gaming/role.nix` (`nixpkgs.config.problems.handlers."gtk+".broken = "warn"`), so only hosts with the gaming role get it.
- **Why:** Nixpkgs marks GTK2 `problems.broken` as a removal notice. Prism needs Zulu 8 for Nomifactory, and Zulu includes GTK2 for Linux JDKs older than 17 with GTK support enabled. The handler downgrades only the `gtk+` broken-package error to a warning.
- **Upstream:** [Nixpkgs #410814](https://github.com/NixOS/nixpkgs/issues/410814) remains open. The package warning asks consumers to migrate before NixOS 27.05.
- **Remove when:** Prism's `zulu8` no longer pulls `gtk+` (dropped, built without GTK, or no longer needed) and nothing else does: Ceres evaluates without the GTK2 warning. If nixpkgs removes `gtk2` first, this handler stops helping and Ceres evaluation fails on the missing attribute; replace the dependency then.
- **Validate:** `all` (toplevel drvPath evaluation for every host proves the scope; Ceres must evaluate with only the GTK2 warning); `ceres` build. Runtime: start Lutris and a Nomifactory instance in Prism with `zulu8`.

### Terminal, agents and services

#### `home-manager-antigravity-skills-dir`

- **Review (2026-12-21):** `required`. Selected and live [Home Manager 1292bd7a](https://github.com/nix-community/home-manager/blob/1292bd7ad19090ec8257dbbc5ad5eda19e065f0a/modules/programs/antigravity-cli.nix#L484) still deploys to `.gemini/antigravity-cli/skills`. [#10049](https://github.com/nix-community/home-manager/issues/10049) is open and [#10228](https://github.com/nix-community/home-manager/pull/10228) closed unmerged. All four agent hosts select Antigravity 1.6.1 and the copy activation, with neither skill tree in `home.file`. ACP discovery and store-backed file reads on 1.6.1 remain unproven.

- **Where:** `modules/home/agents/antigravity.nix` (`home.activation.antigravitySkills` copying real files to `~/.gemini/config/skills` instead of `programs.antigravity-cli.skills`). Enabled on every `sgiath.agents.enable` host (`ceres`, `pallas`, `vesta`, `juno1`).
- **Why:** Two independent constraints block Home Manager's `programs.antigravity-cli.skills`:
  1. Home Manager deploys to `~/.gemini/antigravity-cli/skills`. Standalone `agy` scans both `~/.gemini/antigravity-cli/skills` and `~/.gemini/config/skills`, but T3 Code launches `agy` with `--app-data-dir antigravity-acp`, where ACP only discovers global skills under `config/skills` (reproduced in isolated ACP runs on `1.5.25` and `1.5.27`). T3 Code's `linkAntigravityUserConfig` already symlinks `<profile>/config/skills` to `~/.gemini/config/skills` when it exists; it removes `<profile>/antigravity-cli/skills` only if `~/.gemini/antigravity-cli/skills` no longer resolves (any pre-existing unmanaged host symlink there, such as Vesta's alias to `~/.gemini/config/skills`, survives activation outside Home Manager).
  2. Antigravity's `read_file` resolves symlinks (`realpath`) and rejects targets in `/nix/store/` (`Matches hardcoded system protection boundary rule`; observed 19/19 failures across 16/16 sessions from 2026-12-14 onward). Copying dereferenced regular files (`rsync -aL --delete --chmod=u+w`) into `~/.gemini/config/skills` after `linkGeneration` keeps `realpath` under `$HOME`.
- **Upstream:** Standalone `agy` also reads `.gemini/antigravity-cli/skills`, the path preserved when [#10228](https://github.com/nix-community/home-manager/pull/10228) closed.
- **Selected pin:** Home Manager `1292bd7a` and Antigravity 1.6.1. The prior ACP path reproductions used 1.5.25 and 1.5.27. Store-backed `read_file` rejection was observed on 1.5.32.
- **Remove when:** both (a) selected `home-manager`'s `modules/programs/antigravity-cli.nix` sets `antigravitySkillsDir = ".gemini/config/skills"` (or Antigravity ACP discovers global skills from `antigravity-cli/skills`), AND (b) Antigravity's `read_file` permits reading skill files symlinked into `/nix/store/`. Replace the `home.activation.antigravitySkills` block with `programs.antigravity-cli.skills = ./skills;`.
- **Validate:** `ceres`, `pallas`, `vesta`, `juno1`; confirm the activation script contains `antigravitySkills` copying `./skills/` to `~/.gemini/config/skills/` and `home-manager-files` omits `.gemini/config/skills` and `.gemini/antigravity-cli/skills`. Runtime: after switch, confirm `~/.gemini/config/skills/write-as-sgiath/SKILL.md` is a regular file (not a symlink to `/nix/store`), start a fresh Antigravity thread in T3 Code, and confirm `read_file` succeeds on `<profile>/config/skills/write-as-sgiath/SKILL.md`.

#### `hermes-agent-home-mode`

- **Review (2026-12-21):** `required`. Hermes v1.0.8 still applies 2770 in [both tmpfiles and activation](https://github.com/NousResearch/hermes-agent/blob/a6a705983d77be85fa50121eb5f7768f4f6c321d/nix/nixosModules.nix#L475-L500). [Discovery](https://github.com/NousResearch/hermes-agent/blob/a6a705983d77be85fa50121eb5f7768f4f6c321d/hermes_cli/gateway_runtime_discovery.py#L50-L74) rejects group write for Vesta's `sgiath:hermes` ownership because the primary group is `users`. Both files match [live 6a19426f](https://github.com/NousResearch/hermes-agent/tree/6a19426ffc3a79ec280827cba00b6e618fc52d2b). Keep both 0700 corrections.

- **Where:** `modules/nixos/services/hermes-agent.nix` (activation script `hermes-agent-home-mode` after `hermes-agent-setup`, tmpfiles `z` rule; both set `/home/sgiath/hermes/.hermes` to 0700).
- **Why:** the upstream NixOS module makes HERMES_HOME 2770 owned by `sgiath:hermes`, in `hermes-agent-setup` on every activation and in its tmpfiles `d` rule on boot and switch. Hermes' own gateway discovery (`home_mode_unsafe` in `hermes_cli/gateway_runtime_discovery.py`) only accepts a group-writable home when the group is the owner's private group, so `connect_gateway()` fails with `unsafe_control_permissions` and cron jobs that need the gateway (the Oct 24 and 25 screenshot runs) die with `GatewayUnavailableError`. Both services run as `sgiath` and nothing else needs group access to the home, so 0700 is enough. `stateDir`, `workspace` and the state subdirectories stay 2770; discovery doesn't check them.
- **Upstream:** [Issue #149586](https://github.com/NousResearch/hermes-agent/issues/149586) is open. [PR #151998](https://github.com/NousResearch/hermes-agent/pull/151998) proposes 2750 and remains unmerged.
- **Selected pin:** Hermes `a6a70598` (v1.0.8). The evaluated `z` rule follows the upstream `d` rule and the mode activation follows `hermes-agent-setup`.
- **Remove when:** the selected module leaves HERMES_HOME in a mode discovery accepts (or discovery accepts the module's mode) in both activation and tmpfiles. Remove the activation script and the `z` rule together.
- **Validate:** `vesta`; after switch and after boot `stat -c %a /home/sgiath/hermes/.hermes` is `700` and `connect_gateway()` reaches the gateway. Runtime: authenticate with `connect_gateway()` and query `cron.recover` for a nonexistent job/request; expect `status: missing` without submitting a job or sending a message.
- **Exercised (2026-10-25):** on the pinned module the activation mode commands and the tmpfiles rule both left the fixture home 2770, which the deployed discovery policy rejected with `unsafe_control_permissions`. The full Vesta NixOS build passed and was deployed as `/nix/store/yrdnwi92nz026jc7g7dg8a9j1mx1plnm-nixos-system-vesta-26.11.20261023.3ec6363`. Its ordered activation and two tmpfiles fixture runs passed the real discovery policy. On Vesta, `.hermes` stayed 0700 after switch and another tmpfiles run, the same gateway PID remained active, and an authenticated `cron.recover` probe returned `status: missing` without submitting work. All six job schedules matched their pre-switch fingerprint. Scheduled digest execution itself was not replayed.

#### `pihole-first-run-setup-retry`

- **Review (2026-12-21):** `required`. Vesta and Hygiea select FTL 6.9 with `Restart=on-failure` and a five-second delay. The [23bf3288 setup script](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/nixos/modules/services/networking/pihole-ftl-setup-script.nix#L29-L95) matches [live master ff6e8e44](https://github.com/NixOS/nixpkgs/blob/ff6e8e44fe8aeef391ffa99cb60140ebb52831d5/nixos/modules/services/networking/pihole-ftl-setup-script.nix#L29-L95). It waits for the API but submits the lists only once after signalling FTL. The [6.9.1 release](https://github.com/pi-hole/FTL/releases/tag/v6.9.1) does not change the selected setup script. Neither fresh nor populated state was exercised.

- **Where:** `modules/nixos/services/pi-hole.nix` (`pihole-ftl-setup` `Restart=on-failure`, `RestartSec=5`).
- **Why:** on fresh state the upstream setup script creates `gravity.db`, signals FTL and posts lists immediately; the first request can fail "Database not available".
- **Remove when:** the selected setup script waits for database readiness (or retries list submission) and a disposable fresh-state run provisions all lists without the retry. Never reset production Pi-hole state to test.
- **Validate:** `vesta`; runtime: disposable fresh-state setup succeeds, lists exist, DNS resolves; populated-state rerun stays idempotent.

#### `searx-json-secret-interpolation`

- **Review (2026-12-21):** `required`. [Root 23bf3288](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/nixos/modules/services/networking/searx.nix#L26-L37) and [live master ff6e8e44](https://github.com/NixOS/nixpkgs/blob/ff6e8e44fe8aeef391ffa99cb60140ebb52831d5/nixos/modules/services/networking/searx.nix#L26-L37) have identical modules. Both apply `envsubst` after YAML generation without encoding the credential. Vesta selects SearXNG `24d2ed53` and still uses `jq --rawfile`, the runtime credential and both restart units. Favicon and limiter settings remain empty. No secrets or generated production settings were accessed.

- **Where:** `modules/nixos/services/searx.nix` (`searx-init` replaced with `jq --rawfile`).
- **Why:** upstream `envsubst` interpolates secrets unescaped into JSON strings; jq encodes them correctly while keeping runtime credentials and restart wiring.
- **Upstream:** [Nixpkgs #419149](https://github.com/NixOS/nixpkgs/pull/419149) introduced the substitution. No upstream change providing safe credential serialization was found.
- **Remove when:** the selected module serializes credential strings safely at runtime; reconcile favicon/limiter generation first; keep restart wiring. Credential handling review belongs to the security model.
- **Validate:** `vesta`; runtime: fixture with special characters round-trips, `searx-init` and SearXNG start, a search works.

#### `executor-state-ownership-migration`

- **Review (2026-12-21):** `unknown`. Vesta selects `ghcr.io/rhyssullivan/executor-selfhost:1.6.10`. Its public amd64 image configuration (index `sha256:b9e001775d3e…`) matches [3890d6f5](https://github.com/UsefulSoftwareCo/executor/blob/3890d6f5e5efd1530f0dba0fe23ada95a39caf86/apps/host-selfhost/Dockerfile#L41-L42) and runs as `65532:65532`. The [v2 entrypoint at 82cc0622](https://github.com/UsefulSoftwareCo/executor/blob/82cc06225e2a56a38892c08d249442578b7a91c6/apps/hosted/self-host/entrypoint.sh#L4-L18) prepares different mount points without recursive migration. A read-only check on Vesta found no mismatched owners or groups under `/data/executor` on its current filesystem. Ownership across retained backups and rollback targets remains unverified. Keep `d` and `Z`.

Also covers audit ID `executor-root-to-nonroot-state-migration`.

- **Where:** `modules/nixos/services/executor.nix` (tmpfiles `d` + recursive `Z` for uid/gid 65532 on `/data/executor`).
- **Why:** images up to 1.6.8 ran as root; selected 1.6.10 is distroless nonroot (`USER 65532`, [Dockerfile](https://github.com/UsefulSoftwareCo/executor/blob/3890d6f5e5efd1530f0dba0fe23ada95a39caf86/apps/host-selfhost/Dockerfile#L28)). `Z` migrates existing root-owned state; `d` stays as the ongoing rule.
- **Remove `Z` when:** every retained volume, restored backup and supported rollback target is already 65532-owned; keep the `d` rule aligned with the image UID.
- **Validate:** `vesta`; runtime: read-only owner check (`stat`/`find -not -user 65532`, no content reads), container start/restart, health and persistence.

#### `executor-registry-image-version-selection`

- **Review (2026-12-21):** `required`. Vesta and the updater dry run select image 1.6.10. The [selected release 3890d6f5](https://github.com/UsefulSoftwareCo/executor/blob/3890d6f5e5efd1530f0dba0fe23ada95a39caf86/.github/workflows/publish-selfhost-docker.yml#L4-L10), [latest stable 1.6.11](https://github.com/UsefulSoftwareCo/executor/blob/4c753d3b1c4a5c4c9d926f718c02c0622635f2f6/.github/workflows/publish-selfhost-docker.yml#L4-L10) and [v1 main](https://github.com/UsefulSoftwareCo/executor/blob/5d84c58647e3544b28347e23ac4a7b8a72c8f722/.github/workflows/publish-selfhost-docker.yml#L4-L10) still use manual image publication. The [v2 release process](https://github.com/UsefulSoftwareCo/executor/blob/82cc06225e2a56a38892c08d249442578b7a91c6/RELEASING.md#L201-L204) targets a different repository, `ghcr.io/usefulsoftwareco/executor-selfhost`. There is still no per-release guarantee for the selected registry.

- **Where:** `scripts/update-executor.sh` (highest semver tag on `ghcr.io/rhyssullivan/executor-selfhost`).
- **Why:** not every GitHub release publishes an image (comment: 1.6.9 had none), so the updater follows registry tags, not releases. Concrete version pinning in the module (never `:latest`) is a separate deliberate rule.
- **Exercised (2026-10-01):** `scripts/update-executor.sh --dry-run` → "already at 1.6.10".
- **Remove when:** upstream guarantees a matching image for every release, or the updater design changes deliberately. Matching versions today are not enough.
- **Validate:** `vesta`; runtime: deployed image tag and Executor health after switch.

### Local packages and scripts

#### `katrain-kivy-python-api`

- **Review (2026-12-21):** `required`. [KaTrain 1.21.0 at c1dbd286](https://github.com/sanderland/katrain/blob/c1dbd286c68737621d3b325fb07dd3bb5dc8d372/pyproject.toml#L6-L10) requires Python `>=3.11,<3.14`. Root Python is 3.14.10. Ceres now uses stock [Kivy 2.3.2 at 23bf3288](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/pkgs/development/python-modules/kivy/default.nix#L27-L54) with Python 3.13.18.
- **Where:** `packages/katrain/default.nix` selects `python313Packages` for KaTrain and pysgf.
- **Why:** The [Kivy issue](https://github.com/kivy/kivy/issues/9225) closed on 2026-11-29. KaTrain's interpreter bound remains.
- **Remove when:** the selected KaTrain supports the default Python and the default package set runs the application.
- **Validate:** build `ceres` and `.#katrain`, load a game and check the board, sound and analysis.
- **Exercised (2026-12-21):** the packaged application loaded a 9×9 SGF on Ceres, rendered the board, produced audio in an isolated sink and analyzed E5 on the AMD GPU.

#### `davinci-resolve-mcp-sdk-version`

- **Review (2026-12-21):** `required`. Ceres uses SDK 1.30.0 for [Resolve MCP 11.6.0 (0b150f77)](https://github.com/samuelgursky/davinci-resolve-mcp/blob/0b150f773b4edbbf5e9944a76c6fc0c430107828/requirements.txt#L11-L15) and [Blender MCP 1.0.3 (2cea8d56)](https://projects.blender.org/lab/blender_mcp/src/commit/2cea8d566dde07fbac28a61d698909d69724e853/mcp/pyproject.toml#L12). Both pins and both default branches still require SDK <2. The `mcp.server.fastmcp` import raises `ModuleNotFoundError` in [root SDK 2.3.0](https://github.com/modelcontextprotocol/python-sdk/blob/2118f14f8a19bc158d8a1cf90af58d85d187f849/src/mcp/server/fastmcp.py) and [upstream 2.4.0](https://github.com/modelcontextprotocol/python-sdk/blob/v2.4.0/src/mcp/server/fastmcp.py). Keep the shared SDK 1 recipe.

- **Changed (2026-11-18):** the build runs `packages/davinci-resolve-mcp/check-sdk.py` against the selected source's `requirements.txt`: it fails when the `mcp` requirement rejects the bundled SDK (upstream moved to SDK 2, which would otherwise only fail at runtime: the package is a `runCommand` without a runtime-deps check) and when it accepts nixpkgs' SDK (check whether the bundled one can go); a requirements file without exactly one applicable `mcp` line (markers evaluated) also fails. Resolve MCP 5.3.4 still requires `mcp[cli]>=1.30,<2`; nixpkgs `1a08097f` ships mcp 2.3.0.

- **Where:** `packages/mcp-sdk-1.nix` supplies `packages/blender-mcp/default.nix` and `packages/davinci-resolve-mcp/default.nix`. Resolve checks its requirements in `check-sdk.py`. Blender runs the Python runtime dependency and import checks.
- **Why:** Both servers import `mcp.server.fastmcp`, which nixpkgs' SDK 2.3.0 removed.
- **Upstream / selected pin (2026-12-15):** [Blender MCP 1.0.3](https://projects.blender.org/lab/blender_mcp/src/tag/v1.0.3/mcp/pyproject.toml) requires `mcp[cli]>=1.2.0,<2` and [Resolve MCP 11.1.0](https://github.com/samuelgursky/davinci-resolve-mcp/blob/v11.1.0/requirements.txt) requires `mcp[cli]>=1.30,<2`. Both use [SDK 1.30.0](https://github.com/modelcontextprotocol/python-sdk/releases/tag/v1.30.0) without changing the global Python package set.
- **Remove when:** Switch each server to nixpkgs' SDK once its requirements and imports allow it. Remove Resolve's check when switching Resolve and delete the shared recipe after both switch.
- **Validate:** Run `nix build --no-link .#blender-mcp .#blender-mcp.addon .#davinci-resolve-mcp`. Initialize Blender MCP over stdio and list tools. On Ceres, import Resolve's native scripting module inside its FHS environment, reject unauthenticated HTTP requests, initialize an authenticated MCP session, list tools, and query the running Resolve version through Executor.
- **Exercised:** 2026-10-10: SDK checks (1212 passed), full Ceres and Vesta builds, Juno1 system evaluation, native scripting import, HTTP authentication and Host rejection, authenticated discovery of 37 tools, quiet journald logging, and a live Resolve Studio 21.1.0.17 version query through Executor passed.

#### `t3code-nightly-trusted-networks`

- **Changed (2026-12-27)** — [Nightly 0.1.19-nightly.20261227.6872](https://github.com/pingdotgg/t3code/blob/v0.1.19-nightly.20261227.6872/apps/server/src/peer/PeerLinks.ts) allows plain HTTP to any private IPv4 LAN address. The patch checks the complete minified `peerOrigin` body, substitutes the configured networks for its LAN exception and updates the refusal message. The install check covers private addresses inside and outside the configured ranges.

- **Review (2026-12-21):** `required`. Ceres, Pallas and Vesta select nightly `0.1.18-nightly.20261221.6559`. [Selected b4b620e1](https://github.com/pingdotgg/t3code/blob/b4b620e1445f8589d65af3269d372353a6230e51/apps/server/src/peer/PeerLinks.ts#L178-L202) and [live 8295a8a2](https://github.com/pingdotgg/t3code/blob/8295a8a2392c0a29cddd7e5477c610e2d0f57999/apps/server/src/peer/PeerLinks.ts#L178-L202) still permit plain HTTP only for loopback and Tailscale. The selected unmodified SEA has one `peerOrigin` in `PeerLinks-sPHpvv5R.mjs` and no `T3CODE_TRUSTED_NETWORKS` setting. All three hosts list two Nebula CIDRs and 16 exact names. Stored links and redirects were not exercised.

- **Changed (2026-12-08):** upstream [ca82379a](https://github.com/pingdotgg/t3code/commit/ca82379a) (PR #50119) enabled `minify: true` with `charset: "ascii"` and `keepNames: true` on the server/SEA bundle, folding `peerOrigin` into a comma-joined `const` line with volatile mangled neighbors (`binCli-C9O6f5jf.mjs` in `0.1.16-nightly.20261208.5927`). `packages/t3code-nightly/patch-trusted-networks.py` replaces the line-oriented `trusted-networks.patch`: it locates the single `peerOrigin` definition across `sea/assets/*.mjs`, validates its `URL.parse` and plain-HTTP loopback/tailnet guard shape, wraps only that tailnet call with `__sgiathIsTrustedNetworkOrTailnetHost`, and appends the pure-ASCII helper function; `postPatch` runs `node --check` on the patched chunk before repacking. The guard logic is unchanged, and `check-trusted-networks.sh` now also checks Tailscale passthrough with `T3CODE_TRUSTED_NETWORKS` empty.

- **Changed (2026-12-04):** upstream [68921db9](https://github.com/pingdotgg/t3code/commit/68921db9) (PR #48540) turned on code splitting for SEA CLI assets, moving `PeerLinks.ts` out of `binMain.mjs` into a content-hashed chunk (`binCli-DSPEWItV.mjs` in `0.1.14-nightly.20261204.5690`) with top-level `const peerOrigin = (url) => {`. `packages/t3code-nightly/default.nix` now locates the single `sea/assets/*.mjs` chunk containing that definition in `postPatch` and applies `trusted-networks.patch` directly with zero fuzz (`-F 0`); the guard logic is unchanged.

- **Where:** `packages/t3code-nightly/patch-trusted-networks.py`, run in `packages/t3code-nightly/default.nix` (`postPatch`, followed by `node --check`) against the single `sea/assets/*.mjs` chunk defining `peerOrigin` that `sea-unpack.py` extracts from the release SEA before `node --build-sea` (nixpkgs `nodejs-slim_26`) packs it again; `check-trusted-networks.sh` in the install check. `T3CODE_TRUSTED_NETWORKS` is set from the Nebula CIDRs and peer names in `modules/home/agents/t3code.nix`.
- **Why:** The upstream LAN exception excludes Nebula peer names and IPv6 addresses and trusts unrelated private IPv4 addresses. The nightly accepts the exact names and CIDRs in `T3CODE_TRUSTED_NETWORKS` (empty by default) alongside upstream loopback and Tailscale addresses. It leaves `sendsInClear` unchanged, so T3 still prefers HTTPS or Tailscale over plain HTTP on Nebula and retains its downgrade checks. Names match exactly and without a trailing dot because the guard does not resolve them: only names that `common/nebula.nix` pins to overlay addresses in `/etc/hosts` are listed, never a DNS suffix (the apex `nebula.sgiath.dev` is public, and `ceres.nebula.sgiath.dev.` skips `/etc/hosts`). The setting governs link creation only; T3 does not recheck stored links, so removing an entry does not revoke a link. Upstream also sends MCP requests with fetch's default redirect following (descriptor and OAuth requests use `redirect: "manual"`); worth raising with the issue. Ingress from the LAN to overlay listeners is tracked in [the overlay-listener note](.agents/notes/proposed/bug-fix/2026-11-15-overlay-listeners-lan-ingress.md).
- **Upstream:** [Issue #26840](https://github.com/pingdotgg/t3code/issues/26840) is open. [#30477](https://github.com/pingdotgg/t3code/pull/30477) and [#48213](https://github.com/pingdotgg/t3code/pull/48213) closed unmerged.
- **Remove when:** upstream supports plain HTTP for configured overlay names and CIDRs while rejecting unlisted LAN addresses. Switch the module to its setting and drop the repack.
- **Validate:** `nix build --no-link .#t3code-nightly` (the install check runs `t3 environment link` against trusted and untrusted hosts); runtime: link two hosts over their `http://<host>.nebula.internal:3773` URLs and list projects on the linked one.
- **Exercised (2026-11-15):** the install check failed against the unpatched .4643 (`http://ceres.t3.invalid:9 ... is plain http`) and against an earlier suffix-matching revision (`sub.ceres.t3.invalid` accepted), and passes with this patch. Vesta, on the patched build, linked to Ceres over `http://ceres.nebula.sgiath.dev:3773` with `full-access`; an authenticated MCP `tools/list` and project listing through the link succeeded, and with the variable empty the same link was refused.

#### `t3code-nightly-arm64-sea-page-size`

- **Review (2026-12-21):** `required`. The [selected Node 26.15.1 source](https://github.com/nodejs/node/blob/941629326e97614302fbb7094fc4881da338ca26/deps/LIEF/src/ELF/Binary.cpp#L2771) and [live v26.x](https://github.com/nodejs/node/blob/3c69578dd95c831333c2233323794c10fb47e325/deps/LIEF/src/ELF/Binary.cpp#L2771) still lack [LIEF 5da76859](https://github.com/lief-project/LIEF/commit/5da76859ef9272689a13a2669746d15391cde03a). The hash-verified [ARM64 archive](https://github.com/pingdotgg/t3code/releases/tag/v0.1.18-nightly.20261221.6559) has six compatible, non-overlapping LOAD segments at 16 and 64 KiB. That check covers the published executable only. The local repack regenerates it and has no native 64 KiB proof.

- **Where:** `packages/t3code-nightly/default.nix` (`meta.platforms = [ "x86_64-linux" ]`), so aarch64 evaluation refuses the package. No host uses the nightly CLI on aarch64; `t3code-nightly-desktop` (AppImage, no repack) keeps aarch64.
- **Why:** The local `node --build-sea` repack depends on Node generating loadable ARM64 segments for large-page kernels. The selected ARM64 archive also ships only the GNU build of ffi-rs, so the unconditional musl cleanup would fail.
- **Upstream:** [Node #67048](https://github.com/nodejs/node/issues/67048) remains open. [The nightly includes 8a21c865](https://github.com/pingdotgg/t3code/compare/8a21c8651e9c2e7019d86ee50fe1727e4faa17e7...b4b620e1445f8589d65af3269d372353a6230e51) (4,819 ahead, 0 behind), which removed T3's direct postject workaround. The [tsdown build](https://github.com/pingdotgg/t3code/blob/b4b620e1445f8589d65af3269d372353a6230e51/apps/server/vite.config.ts#L122-L139) retains a separate [ARM64 archive check](https://github.com/pingdotgg/t3code/blob/b4b620e1445f8589d65af3269d372353a6230e51/scripts/build-cli-archive.ts#L665-L670).
- **Selected pin:** Nightly `0.1.18-nightly.20261221.6559` (`b4b620e1`) repacks on `nodejs-slim_26` 26.15.1 from [nixpkgs-master ff6e8e44](https://github.com/NixOS/nixpkgs/tree/ff6e8e44fe8aeef391ffa99cb60140ebb52831d5).
- **Remove when:** the selected Node's `--build-sea` works on 16/64 KiB page arm64 kernels, or the repack injects with postject. Then add `aarch64-linux` back, make the musl cleanup tolerate the missing ffi-rs build, and build natively.
- **Validate:** native aarch64 build of `.#t3code-nightly` (its install check runs `t3 --version`) on a 64 KiB page kernel.

#### `katrain-chardet-major-version`

- **Review (2026-12-21):** `required`. [KaTrain 1.21.0 (c1dbd286)](https://github.com/sanderland/katrain/blob/c1dbd286c68737621d3b325fb07dd3bb5dc8d372/pyproject.toml#L23) is both the selected release and upstream HEAD. It requires `chardet>=5.2.0,<6`. Ceres still supplies 6.0.0.post1. Keep the relaxation pending compatible versions and non-UTF-8 import tests.

- **Where:** `packages/katrain/default.nix` (`pythonRelaxDeps` for `chardet`).
- **Why:** KaTrain sets an upper bound below the chardet version supplied by nixpkgs.
- **Remove when:** the selected KaTrain accepts the selected chardet (or a compatible chardet is used).
- **Validate:** `ceres`; runtime: import non-UTF-8 SGF/NGF/GIB files, names/comments decode.

#### `katrain-bundled-katago-appimage`

- **Review (2026-12-21):** `required`. The [KaTrain 1.21.0 source at c1dbd286](https://github.com/sanderland/katrain/tree/c1dbd286c68737621d3b325fb07dd3bb5dc8d372/katrain/KataGo) still contains a type-2 AppImage. The engine in the existing Ceres output needs `libOpenCL.so.1` and `libzip.so.4`. Root libzip 1.11.4 provides soname 5. The packaged engine analyzed a move on Ceres using AMD OpenCL (`gfx1030`). Extraction and the bundled library are still needed.

- **Where:** `packages/katrain/default.nix` (extract bundled OpenCL KataGo AppImage, keep its `libzip.so.4`, drop Windows assets).
- **Why:** avoids FUSE/AppRun assumptions in the sandbox; nixpkgs libzip has another soname. Keeps upstream's engine rather than silently switching to nixpkgs KataGo.
- **Remove when:** the selected release ships a NixOS-compatible engine with OpenCL and ABI deps, or extraction becomes unnecessary.
- **Validate:** `ceres`; runtime: OpenCL engine analysis and a move on Ceres (`--help` is not proof).

#### `katrain-opencl-test-exclusion`

- **Review (2026-12-21):** `candidate`. [KaTrain 1.21.0 at c1dbd286](https://github.com/sanderland/katrain/blob/c1dbd286c68737621d3b325fb07dd3bb5dc8d372/tests/test_ai.py#L27-L45) starts the real engine and skips the test in upstream CI. The normal package runs the other 55 tests in about two seconds. A separate sandbox run with software OpenCL passed all 56 twice in 818 and 814 seconds. Keep that cost out of routine updates.
- **Where:** `packages/katrain/default.nix` excludes only `test_ai_strategies`. Also covers `package-katrain-opencl-test`.
- **Why:** the build sandbox has no GPU. [Root KataGo 1.16.5](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/pkgs/by-name/ka/katago/package.nix) with the Eigen backend rejects the bundled model's `ACTIVATION_SILU`.
- **Remove when:** the test is hermetic or CPU-backed, or deterministic software OpenCL is acceptable for routine builds.
- **Validate:** build `ceres` and `.#katrain` with all tests. The separate run used PoCL 7.2's `etc/OpenCL/vendors` for `OCL_ICD_VENDORS` and pointed the source tree's KataGo at the installed ELF with its Nix loader. Both builds used the same runtime dependencies. The regular package rendered a game, produced audio and analyzed E5 on the AMD GPU.

#### `whiteboard-angle-runpath`

- **Review (2026-11-15):** `required`. Selected/latest Whiteboard advanced to [0.5.2/03d373ab](https://github.com/devdotfast/whiteboard/releases/tag/v0.5.2), but the exact selected DEB’s libGLESv2.so still has no RPATH/RUNPATH and contains libEGL.so.1/libGL.so.1 loader names. The existing selected package’s library includes libglvnd 1.7.0 on RUNPATH after the local adaptation. The source/artifact constraint is unchanged; no Wayland canvas runtime proof establishes removal.

- **Where:** `packages/whiteboard/default.nix` (runtime dlopen deps; libglvnd appended to all relevant RUNPATHs).
- **Why:** bundled ANGLE loads libEGL/libGL itself; `runtimeDependencies` only reaches executables.
- **Upstream:** [Whiteboard v0.5.2](https://github.com/devdotfast/whiteboard/releases/tag/v0.5.2) (`03d373ab`) remains the latest release.
- **Remove when:** a selected package/native build resolves EGL/GL without the extra RUNPATH.
- **Validate:** `desktop`; runtime: `whiteboard-desktop` and CLI-launched desktop render a canvas on Wayland.

#### `whiteboard-cli-desktop-environment`

- **Review (2026-11-15):** `required`. Selected Whiteboard is now [0.5.2/03d373ab](https://github.com/devdotfast/whiteboard/blob/03d373ab0bf64ae3e3a5e4e1e592cb4fd173871d/packages/review/src/review-app-launcher.ts#L310-L347). Its exact DEB confirms the same launcher contract as source and live main: environment variables are cleared upstream, but Electron launches process.execPath and the fallback remains /usr/bin/review-desktop. Nothing material changed in the remaining wrapper requirement; retain shared git/xdg-utils PATH and desktop wiring pending cold/warm/direct-launch and external-link checks.

- **Where:** `packages/whiteboard/default.nix` (both wrappers add git/xdg-utils; desktop clears `ELECTRON_RUN_AS_NODE`/`VSCODE_*`; CLI sets `ELECTRON_RUN_AS_NODE`; desktop file `Exec` rewritten).
- **Why:** the CLI launches the desktop through `process.execPath`, bypassing the desktop wrapper.
- **Upstream:** [Selected 03d373ab](https://github.com/devdotfast/whiteboard/blob/03d373ab0bf64ae3e3a5e4e1e592cb4fd173871d/packages/review/src/review-app-launcher.ts#L310-L347) and [live d64c715a](https://github.com/devdotfast/whiteboard/blob/d64c715aec7f82c32c7b98aeb079edc1dcf3a1fa/packages/review/src/review-app-launcher.ts#L310-L347) retain the same Linux launch paths.
- **Remove when:** the selected CLI routes launches through a supported wrapper keeping the environment on cold/warm launch.
- **Validate:** `desktop`; runtime: CLI-initiated and direct desktop launches from an environment containing the Electron/VSCode variables; git and external links work.

#### `nak-network-check-disable`

- **Review (2026-12-21):** `required`. The package exposed through Ceres is [nak 0.23.0 (e4aa9a64)](https://github.com/fiatjaf/nak/blob/e4aa9a6471b653268a999f8f7ef10546d3ce5095/cli_test.go#L165-L180). Both the pin and [live 36ae98ea](https://github.com/fiatjaf/nak/blob/36ae98eab3a7d1ff6889263ebfb2d551ed55ac29/cli_test.go#L165-L180) still request events from `nos.lol`. `doCheck = false` remains in effect. No relay was contacted or offline-only sandbox test set demonstrated.

Also covers audit ID `package-nak-network-tests`.

- **Where:** `packages/nak/default.nix` (`doCheck = false`); package exposed by the flake, absent from host profiles.
- **Why:** The suite mixes public relay requests with offline tests, so disabling the full suite skips some tests that could run offline.
- **Remove when:** upstream makes relay tests opt-in/hermetic, or packaging selects only offline tests that pass in the sandbox.
- **Validate:** package build with checks and network disabled (meaningful tests run) plus `ceres`/`vesta`/`juno1` boundary; runtime: `nak` help and offline encode/decode.

#### `cross-architecture-nixos-rebuild-no-reexec`

- **Review (2026-12-21):** `candidate`. Ceres selects nixos-rebuild 27.05. [Root 23bf3288](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/pkgs/by-name/ni/nixos-rebuild/src/nixos_rebuild/services.py#L28-L79) and [live master ff6e8e44](https://github.com/NixOS/nixpkgs/blob/ff6e8e44fe8aeef391ffa99cb60140ebb52831d5/pkgs/by-name/ni/nixos-rebuild/src/nixos_rebuild/services.py#L28-L79) attempt the target build first, then catch a failed exec and restart the local executable. The [dispatcher at 23bf3288](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/pkgs/by-name/ni/nixos-rebuild/src/nixos_rebuild/__init__.py#L369-L378) skips re-exec with `--store-path`. Local and signed remote dispatch tests confirmed this with activation mocked, so those two calls dropped the flag. Only the native flake path attempted re-exec in the control test. An authorized cross-architecture switch still needs to demonstrate the fallback.

- **Where:** `packages/update/default.nix` passes `--no-reexec` in `deployNative` for `--juno<N>` and `--hygiea`.
- **Why:** with an aarch64 build host and target, re-exec attempts to run an aarch64 executable on Ceres before falling back.
- **Remove when:** the selected rebuild keeps a runnable local binary for x86→aarch64 deployment.
- **Validate:** `ceres`, `juno1`; runtime: an authorized `update --juno1`.

#### `burn-iso-hybrid-mbr-key-partition`

- **Review (2026-12-21):** `required`. The [23bf3288 builder](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/nixos/modules/installer/cd-dvd/iso-image.nix#L997-L1004) produced an ISO with the backup GPT header at the last image sector and the EFI partition inside the first MBR entry. On an enlarged disposable copy, the script's `sfdisk` append preserved both original entries and added a 64 MiB FAT partition beyond the ISO. QEMU booted the installer, resolved `SGIATH-KEYS` to partition 3 and read a dummy file from a read-only mount.

- **Where:** `packages/burn-iso/default.nix` (settle/unmount, append `SGIATH-KEYS` via `sfdisk` to the hybrid ISO's MBR).
- **Why:** hybrid GPT/MBR geometry overlaps and the kernel reads the MBR; gptfdisk is unsuitable. No upstream issue; local layout evidence only.
- **Upstream:** no external fix/issue is identified: this is a local hybrid-ISO layout adaptation, not a package bug. Recheck the generated image geometry when its pinned inputs change.
- **Remove/change when:** the generated ISO geometry supports another strategy, proven on disposable media.
- **Validate:** `iso`; runtime: loop device/VM or expendable USB with fake keys boots and exposes the key partition.

### Kernels

#### `dgx-spark-nvidia-kernel-cve-2026-98432`

- **Review (2026-12-21):** `required`. [Selected and live DGX 524d240f](https://github.com/graham33/nixos-dgx-spark/blob/524d240f9c3383230f868e00e2007bfcd7729dc4/kernel-configs/nvidia-kernel-source.nix#L1-L6) still pins [NV-Kernels ae07646a](https://github.com/NVIDIA/NV-Kernels/tree/ae07646a606b3f18707246b0762464452cb40cbe) (7.0.14-nvidia, 1019.19). Juno1's evaluated kernel includes the local backport. The [Ubuntu notice](https://ubuntu.com/security/notices/USN-9045-1) lists 1025.26 and [NVIDIA 7.0-next](https://github.com/NVIDIA/NV-Kernels/tree/89c8b05cb0aaf17ef3b6bbcc181907d95c355523) is at 1028.29. Neither establishes that the selected source meets the removal gate. No kernel build, boot or remediation was verified.

- **Where:** `modules/nixos/hardware/dgx-spark.nix` (`boot.kernelPatches`), `modules/nixos/hardware/cve-2026-98432-ipv4-opt-rcu.patch` (the upstream commit, unmodified).
- **Why:** CVE-2026-98432 is a use-after-free. `inet_sock_destruct()` and `tcp_v4_reqsk_destructor()` free IPv4 options with plain `kfree()` while the SYNACK paths read them under `rcu_read_lock()` only. The patch changes both to `kfree_rcu(..., rcu)`. It goes through `boot.kernelPatches` because the kernel is built inside the upstream module; NixOS appends the patch in the `.override` of `boot.kernelPackages`.
- **Upstream:** [Linux e3f33b0a](https://github.com/torvalds/linux/commit/e3f33b0a1d89d738e2b913dab519226eaf76e15b) was committed on 2026-10-05. Check the exact DGX input on each review because NVIDIA rewrites the `-next` branches.
- **Selected pin:** `dgx-spark` 524d240f selects NV-Kernels ae07646a (`7.0.14-nvidia`, tag `Ubuntu-nvidia-7.0-7.0.0-1019.19_24.04.2`), with plain `kfree()` at [af_inet.c#L165](https://github.com/NVIDIA/NV-Kernels/blob/ae07646a606b3f18707246b0762464452cb40cbe/net/ipv4/af_inet.c#L165) and [tcp_ipv4.c#L1232](https://github.com/NVIDIA/NV-Kernels/blob/ae07646a606b3f18707246b0762464452cb40cbe/net/ipv4/tcp_ipv4.c#L1232).
- **Remove when:** the NV-Kernels source selected by `inputs.dgx-spark` has `kfree_rcu(..., rcu)` in both destructors. The patch then stops applying and fails the kernel build, which is the prompt to check. Remove the `boot.kernelPatches` entry and the patch file together.
- **Validate:** `juno1`, including the native build. `nix derivation show` on `.#nixosConfigurations.juno1.config.boot.kernelPackages.kernel.drvPath` lists the patch in `patches`, and patching runs without fuzz. Runtime: after `update --juno1` and a reboot, `/run/booted-system/kernel` and `/run/current-system/kernel` resolve to the same rebuilt kernel, and the host boots with Nebula, RoCE and the GPU working. A switch without a reboot leaves the old kernel running.
- **Exercised (2026-10-30):** static only. The patches of the evaluated `linux-7.0.14-nvidia` derivation were applied with `--fuzz=0` to the pinned `af_inet.c` and `tcp_ipv4.c`: the unpatched derivation (s5jj8l7a) failed the destructor check and the patched one (rp8zlrpx) passed. The Juno1 toplevel evaluates, its derivation closure selects the patched kernel, the NVIDIA module derivation depends on it, and the upstream module's `overrideAttrs` reference scrubbing is unchanged. The kernel was not built or booted and the bug was not reproduced; Juno1 must be treated as vulnerable until this is deployed and rebooted.

#### `sctp-module-block`

- **Review (2026-12-21):** `required`. The [mitigation advisory](https://www.mycert.org.my/portal/advisory?id=MA-1512.112026) does not establish a fix across the selected kernels. All five host configurations and the live ISO's generated modprobe configuration contain both `blacklist sctp` and `install sctp …/false`. On the running Ceres, Vesta and Hygiea systems, `/sys/module/sctp` was absent and `modprobe --showconfig` directed installation to `false`. Pallas and Juno1 were offline.

- **Where:** `modules/nixos/common/security.nix` (ungated: `boot.blacklistedKernelModules = [ "sctp" ]` and `install sctp .../false` in `boot.extraModprobeConfig`), so it applies to every host including Hygiea.
- **Why:** the kernel SCTP send path has a use-after-free/double free (introduced in 4.15) that Xint chained with nginx2root to get root from an nginx worker, including from a container. Details are withheld until a kernel fix exists. Every host has `CONFIG_IP_SCTP=m`, and an unprivileged `socket(..., IPPROTO_SCTP)` autoloads it; the blacklist stops alias autoloading and the `install` line refuses an explicit `modprobe`. Nothing on these hosts uses kernel SCTP (WebRTC data channels run SCTP in userspace).
- **Upstream:** no kernel patch or CVE published as of 2026-11-18 ([Xint section 6](https://xint.io/blog/nginx2root-remote-code-execution)).
- **Selected pin:** [Root 23bf3288](https://github.com/NixOS/nixpkgs/tree/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6) selects XanMod 7.3.9-xanmod1 on Ceres, 7.3.9 on Pallas and the ISO, and 6.18.68 on Vesta and Hygiea. Juno1 selects [ae07646a](https://github.com/NVIDIA/NV-Kernels/tree/ae07646a606b3f18707246b0762464452cb40cbe) (7.0.14-nvidia).
- **Remove when:** every selected kernel contains the SCTP fix, or keep it permanently since SCTP is unused. Neither unloads an already loaded module; a host with `sctp` in `/sys/module` needs a reboot.
- **Validate:** `all`; each host's `environment.etc."modprobe.d/nixos.conf".text` contains both lines. Runtime: `sudo modprobe sctp` fails and `/sys/module/sctp` is absent.

#### `pallas-alc298-speaker-init`

- **Review (2026-12-21):** `required`. Pallas still enables the speaker service. Its fetched [Linux 7.3.9 codec source](https://github.com/gregkh/linux/blob/d88db0afbbce4f1e9d73fcd16ec4ed872b6a5bc5/sound/hda/codecs/realtek/alc269.c#L8502-L8505) matches the stable tag. It and [mainline 64d0b2eb](https://github.com/torvalds/linux/blob/64d0b2eb8742862beb59c400a33fafcf924f1165/sound/hda/codecs/realtek/alc269.c#L8772-L8775) list Razer 1a58:2023 and 1a58:300e only. Neither has a quirk for 1a58:2020. Boot, resume and microphone checks remain hardware-dependent.

- **Where:** `systems/pallas/audio.nix` (udev rules starting `pallas-speaker-init.service`, which replays the vendor verb sequence through `hda-verb`, the same run after resume, runtime PM off for the codec).
- **Why:** the Blade 14 (2023) speaker amplifier behind the ALC298 codec (10ec:0298, subsystem 1a58:2020) stays silent until it receives a vendor coefficient sequence ([yadu-tv/rb14-2023-audio-fix](https://github.com/yadu-tv/rb14-2023-audio-fix) `e3d9b205`). Linux has no quirk for this SSID.
- **Remove when:** the selected Pallas kernel has a quirk for 1a58:2020 and the speakers play without the service. Recheck the microphone priority rule then: it compensates for a jack microphone that the codec reports after the sequence.
- **Validate:** `pallas`; runtime: speakers play after boot and after resume; dictation uses the internal microphone.

### Security exceptions

Records from the security lifecycle audit. Bundled runtimes are invisible to nixpkgs `knownVulnerabilities`, so these deadlines are checked here. No `permittedInsecurePackages`, `allowInsecure`, `knownVulnerabilities` or `NIXPKGS_ALLOW_INSECURE` exists in the repository (2026-10-10).

#### `whiteboard-bundled-electron`

- **Review (2026-12-21):** `watch`. **Electron 43 reaches [end of support](https://releases.electronjs.org/schedule.json) on 2027-01-05, in 15 days.** Ceres, Pallas and Vesta include Whiteboard 0.5.2. The [selected metadata at 03d373ab](https://github.com/devdotfast/whiteboard/blob/03d373ab0bf64ae3e3a5e4e1e592cb4fd173871d/apps/review-desktop/code-oss/package.json#L177) and [live d64c715a](https://github.com/devdotfast/whiteboard/blob/d64c715aec7f82c32c7b98aeb079edc1dcf3a1fa/apps/review-desktop/code-oss/package.json#L177) pin 43.8.6. Static inspection found `Electron/43.8.6` in the exact DEB and the existing packaged executable. Keep the deadline warning until the packaged runtime changes.

Also covers audit ID `package-whiteboard-bundled-electron`.

- **Where:** `packages/whiteboard/default.nix` packages a binary DEB with its own Electron runtime.
- **Historical status (2026-10-10):** `watch` - Electron 43 EOL **2027-01-05** ([schedule](https://releases.electronjs.org/schedule.json)). Selected = latest upstream [v0.2.4](https://github.com/devdotfast/whiteboard/releases/tag/v0.2.4) (5b00f0e6) pins 43.7.9 ([electron checksums](https://github.com/devdotfast/whiteboard/blob/v0.2.4/apps/review-desktop/code-oss/build/checksums/electron.txt)); the packaged `share/whiteboard/whiteboard` of the selected `whiteboard-0.2.4` reports `Electron/43.7.9` (checked 2026-10-10). The earlier Electron 42 deadline (2026-10-20) no longer applies. On each manual review, warn before the date; after it, set `expired` and report.
- **Remove when:** the package no longer bundles its own Electron. Until then, move the deadline to the packaged major's EOL on each update (verify both source metadata and packaged runtime).
- **Validate:** `desktop`; runtime: desktop launch, CLI-to-desktop launch, one review/canvas flow.

## Deliberate choices (not upstream workarounds)

Not part of the manual upstream review. Revisit only when the named trigger
happens; do not remove them because upstream changed. Group names are stable.

| Group | Audit IDs | Where | Why it is not a workaround / revisit trigger |
| --- | --- | --- | --- |
| `channel-selection` | `master-channel-node26-selection`, `master-channel-factorio-experimental-selection` | `overlays/sgiath/default.nix` | Freshness preference for Node and the Factorio client. Revisit on freshness-policy change. |
| `executor-nebula-integrations` | `executor-private-network-access` | `modules/nixos/services/executor.nix`, `modules/home/agents/davinci-resolve-mcp.nix` | The personal self-hosted Executor may call authenticated MCP services on Nebula. `EXECUTOR_ALLOW_LOCAL_NETWORK=true` permits private endpoints; Resolve MCP binds only its Nebula address and requires a runtime bearer token. Revisit if Executor gains a narrower per-integration address allowlist. |
| `release-pins` | `ordinary-root-release-pins`, `standard-input-follows-and-overlays`, `flake-binary-cache-configuration` | `flake.nix`, `scripts/update-inputs.sh` | Ordinary tagged/immutable input refs advanced by the release updater, per-input `nixpkgs` follows, module wiring, upstream overlays, and substituter/key preferences. Hyprland's nixpkgs not following root is tracked in `desktop-hyprland-mesa-abi`. Trust/cache changes are separate scope. |
| `bird-product` | `bird-native-linux-chromium-cookie-source`, `bird-standard-pnpm-recipe`, `hermes-bird-vesta-command-adapter` | `vendor/bird/src/lib/cookies.ts`, `vendor/bird/src/lib/chromium-cookies.ts`, `packages/bird/default.nix`, `modules/nixos/services/hermes-bird-vesta.sh` | Required read-only open-Chromium cookie reading (v11 keyring unsupported), normal pnpm recipe, digest command adapter. Credential/security changes need the security model. |
| `package-recipes` | `local-product-packaging`, `katrain-package-integration-details`, `whiteboard-legacy-alias-removal`, `quickshell-qtmultimedia-extension`, `quickshell-multimedia-and-qml-tooling` | `packages/`, `modules/home/desktop/quickshell.nix` | Ordinary reproducible packaging, binary relocation, QtMultimedia for video wallpaper. |
| `updater-and-maintenance` | `dnd5etools-split-image-release-policy`, `local-maintenance-and-installer-commands`, `development-shell-and-input-updater-policy`, `nebula-certificate-mobile-helpers` | `packages/dnd5etools/`, `packages/update/`, `packages/clear-cache/`, `packages/fix-images/`, `packages/live-install/`, `packages/burn-iso/`, `scripts/`, `shells/default.nix` | Local tools and update policy (dnd5etools images advanced manually by decision). |
| `security-policy` | `whiteboard-user-namespace-sandbox`, `grok-sandbox-off`, `installer-exported-keys-and-mobile-config`, `factorio-default-fetch-flow`, `matrix-livekit-runtime-turn-settings`, `normal-service-restart-and-auth-integrations` | `packages/whiteboard/default.nix`, `modules/home/agents/base.nix`, `packages/burn-iso/default.nix`, `scripts/nebula-mobile.sh`, `modules/nixos/gaming/role.nix`, `modules/nixos/services/matrix.nix`, agent/service modules | Intentional security-sensitive decisions: inert setuid helper removed (user-namespace sandbox, no `--no-sandbox`), explicit `GROK_SANDBOX=off`, exported installer keys, approved Factorio client fetch flow, runtime credential serialization, service restart/auth boundaries. Change only by owner/security decision; never auto-remove. |
| `session-lifecycle` | `desktop-once-per-session-startup`, `desktop-launcher-independent-app-cgroups`, `herdr-managed-desktop-environment`, `docker-delayed-workstation-start`, `qml-local-reactivity-patterns`, `quickshell-icon-lookup-cost` | `modules/home/desktop/role.nix`, `modules/home/programs/chat.nix`, `modules/home/programs/email.nix`, `modules/home/agents/herdr-server.nix`, `modules/home/desktop/quickshell/`, `modules/nixos/services/docker.nix` | Required once-per-session startup, app cgroup isolation, Herdr daemon ownership and graphical environment, boot policy, local QML patterns, launcher icon omission (owned by the proposed icon-lookup note). |
| `module-wiring` | `stylix-global-overlay-ownership`, `worktrunk-module-precedence`, `noctalia-v5-module-and-visual-contract`, `herdr-theme-parser-integration`, `theme-base16-dark-metadata` | `modules/nixos/desktop/stylix.nix`, `modules/home/desktop/stylix.nix`, `modules/home/terminal/worktrunk.nix`, `modules/home/terminal/herdr.nix`, `modules/home/desktop/noctalia.nix`, `themes/`, `flake.nix` module lists | Chosen module providers (HM worktrunk module enabled with upstream's `homeModules.default` supplying the flake package default; HM Noctalia instead of the flake module), overlay ownership, theme data contract. Change only with the provider design. |
| `host-product-choices` | `host-hardware-and-build-resource-choices`, `networking-and-live-iso-forces`, `gaming-steam-lutris-prism-overrides`, `foundry-release-channel-override`, `hermes-feature-groups-and-user`, `gtk-chromium-wayland-preferences`, `other-package-selection-and-styling-preferences` | `modules/nixos/hardware/`, `systems/`, `modules/nixos/common/`, `modules/nixos/gaming/role.nix`, `modules/home/gaming/role.nix`, `modules/nixos/services/foundryvtt.nix`, `modules/nixos/services/hermes-agent.nix`, desktop modules | Hardware, network, game, licensing and appearance choices. |

## Resolved history

| ID | Resolved | Evidence |
| --- | --- | --- |
| `nginx-2026-11-security-release` | 2026-12-21 | [Root 23bf3288](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/pkgs/servers/http/nginx/stable.nix#L4) ships 1.30.9, above the [1.30.7 threshold](https://nginx.org/en/security_advisories.html). Vesta built without the guard. The unchanged service binary `5pnm0nq2…` matched the running master. Direct HTTPS requests to sinai.camp and Matrix's versions endpoint returned 301 and 200 over HTTP/2. |
| `pihole-module-src-tag` | 2026-12-21 | [nixpkgs#588606](https://github.com/NixOS/nixpkgs/pull/588606) fixed the tag lookup. [Root 23bf3288](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/nixos/modules/services/networking/pihole-ftl.nix#L510) reads `src.tag`. Vesta and Hygiea built with plain `pkgs.pihole`. Both versions files matched the live files byte for byte with `CORE_VERSION=v6.6` and FTL active. |
| `otelcol-contrib-swiss-go127` | 2026-12-21 | [0.166.0 at 23bf3288](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/pkgs/tools/misc/opentelemetry-collector/releases.nix#L15-L24) uses Go 1.27.4 and [Swiss 33344443](https://github.com/cockroachdb/swiss/blob/333444432258d4c36b77454e016496ab67ee9ca2/runtime_go1.20.go#L25). Removing the 0.155.0 override preserved the x86_64 and Juno1 derivations (`dppipa9z…`, `dwd05p2h…`). The three x86_64 hosts and collector built. Both Ceres and Vesta agents and Vesta's collector ran the selected binary, and new Ceres logs and traces reached ClickHouse. Native Juno1 exception above. |
| `dgx-spark-tools-128bit-types` | 2026-12-21 | [DGX 524d240f](https://github.com/graham33/nixos-dgx-spark/blob/524d240f9c3383230f868e00e2007bfcd7729dc4/modules/dgx-spark.nix#L50-L68) fetches Linux `10a47fb6` directly. Removing the overlay left Juno1's full `plad88l2…-linux-7.0.14-nvidia.drv` byte-identical with exactly one 128-bit patch (`fqmzvxyf…`) and the separate CVE backport. The kernel and `resolve_btfids` were not built natively, as agreed above. |
| `katrain-kivy-cython-long` | 2026-12-21 | [Stock Kivy 2.3.2 on 23bf3288](https://github.com/NixOS/nixpkgs/blob/23bf3288d87fd6d46b0f2ef6e7050b770839f5d6/pkgs/development/python-modules/kivy/default.nix#L27-L54) uses Cython 3.2.5 and handles mtdev. KaTrain and Ceres built without local Kivy packaging or Python 2 source edits. The board and analysis worked on Ceres. This pairing avoids the Cython 3.3 failure. The [Python constraint](#katrain-kivy-python-api) remains. |
| `comfyui-rocm-int8-probe` | 2026-12-21 | sgiath retired the unused ComfyUI setup on all hosts. The patch no longer applied to [the selected input](https://github.com/utensils/comfyui-nix/tree/0119778aeaacbb25086c4d207cb8c97f02f147fb). No runtime or upstream fix is claimed. |
| `comfyui-python-package-set` | 2026-12-21 | Removed the private Python package set with the ComfyUI input and cache registration. No remaining input pin changed. |
| `comfyui-open-clip-broken-allowance` | 2026-12-21 | The retired overlay was the only caller of this broken-package allowance. |
| `comfyui-service-overlay-selection` | 2026-12-21 | Removed the service module and its explicit package selection. No host had a ComfyUI unit before or after. |
| `comfyui-rocm-platform-guard` | 2026-12-21 | The custom ROCm package and its platform guard are gone. All five hosts still evaluate. |
| `comfyui-qwen-memory-policy` | 2026-12-21 | Removed the Qwen image workflows, memory settings and model downloader. Model files and runtime data were left alone. Ceres still enables llama.cpp. |
| `comfyui-retired-source-wheel-backport` | 4b9bbf78 | Local ComfyUI 0.37.0 + frontend/templates/docs/kitchen/aimdo backport removed; pinned comfyui-nix `versions.nix` supplies them. |
| `comfyui-retired-template-media-assets02-injection` | 4b9bbf78 | Pinned `nix/vendored-packages.nix` includes media-assets-02. |
| `comfyui-retired-rocm-launcher-library-order` | 4b9bbf78 | Pinned `nix/packages.nix:370-378` orders torch libs before the host driver dir; packaged torch import/GPU discovery verified 2026-10-01. |
| `minio-insecure-package-allowance` | 8134472e | Removed together with its host. |
| `agent-orchestrator-tmux-locale-shim`, `agent-orchestrator-go-patchelf-rpath`, `agent-orchestrator-angle-dlopen`, `agent-orchestrator-bundled-electron` | 5549fac4 | Removed together with `packages/agent-orchestrator` (last selected 0.13.4); no consumer remains at 9426fcce. Upstream v0.13.6 still resolves Electron 33.4.11 (EOL 2025-04-28), so reintroducing the package reopens the expired exception. |
| `clawpatch-trust-lockfile` | 5549fac4 | Removed together with `packages/clawpatch` (last selected 0.8.2); no `trust-lockfile`/`prePnpmInstall` remains at 9426fcce. Upstream v0.8.2 keeps `minimumReleaseAge: 2880`; reintroducing the package must not carry the bypass forward without an owner decision. |
| `relay-tester-check-disable` | 2026-10-10 | Re-enabled the default Rust check phase: pinned a8483f82 (= upstream HEAD) defines no tests. Owner validates the package build with checks after removal. |
| `stylix-release-check-suppression` | 2026-10-10 | Release checks re-enabled: NixOS, Home Manager and Stylix all report 26.11 at 9426fcce, so nothing was suppressed. Owner validates `desktop` builds without release warnings. |
| `ollama-rocm-gfx-override-dormant` | 2026-11-12 | Removed together with `modules/nixos/services/ollama.nix`, which no host enabled; Ceres runs llama.cpp on Vulkan (`services/llama-cpp.nix`) instead, with no ROCm target override. The RX 6950 XT is native gfx1030, so the 10.3.0 override was a no-op. |
| `home-manager-gpg-ssh-unit-cycle` | 2026-10-10 | Override removed: pinned Home Manager dfadbe51 contains e9cbe698 and no longer orders `set-SSH_AUTH_SOCK` against socket providers (2026-10-01 read-only comparison gave identical fields). Owner validates `all` and a real login without the ordering cycle. |
| `amd-radv-nofibril` | 2026-10-10 | Flag removed: selected Mesa 26.1.5 `radv_perftest_options` has no `nofibril`, so it was a no-op. Owner compares a game/shader-compilation workload on Ceres after removal. |
| `davinci-resolve-21-1-republished-hash` | 2026-10-10 | Overlay removed: root nixpkgs contains NixOS/nixpkgs#562336 (748f45f3) and its corrected hashes; upstream `davinci-resolve-studio` is used. The only consumer stays commented out in `systems/ceres/home/default.nix`. Owner validates the package and licensed runtime on enablement. |
| `sops-nix-build-go126-fork` | 2026-10-10 | Input moved to `github:Mic92/sops-nix`, locked at the same 16954c1c (identical narHash; Mic92 master contains it). Owner validates `all` and sops activation after removal. |
| `pihole-ftl-gcc16-unused-counter` | 2026-10-28 | Overlay and patch removed: root nixpkgs selects FTL 6.8, whose `src/config/validator.c` `sanitize_dns_hosts` (lines 1016-1024) already lacks the counter ([pi-hole/FTL#2939](https://github.com/pi-hole/FTL/pull/2939), merged 2026-07-07), so the backport failed to apply (`Reversed (or previously applied) patch detected!`). The unchanged package build reproduced that failure; after removal the upstream cached package and full Vesta toplevel build pass. Runtime checks remain for deployment: `pihole-ftl` healthy, local `dns.hosts` names and public DNS answer. |
| `desktop-hyprland-elf-wrapper` | 2026-10-29 | Override removed: selected Hyprland v0.57.0 (0aa6745f) `nix/default.nix` takes `makeBinaryWrapper` directly (lines 7, 167) and wraps `bin/Hyprland` with `wrapProgram` adding binutils, hyprland-guiutils, pciutils and pkgconf to PATH (lines 255-263), so the stale `makeWrapper` override failed evaluation (`unexpected argument 'makeWrapper'`). After removal `programs.hyprland.package` is the unmodified upstream derivation and the full Ceres toplevel builds; `ensure-wrapper-integrity` accepts the ELF launcher and validates all capabilities. Runtime launch through greetd's `start-hyprland` with screen sharing remains unchecked pending activation. |
| `preview-share-picker-region-coordinates` | 2026-11-05 | Retired with the 0.3.1 pin (`preview-share-picker-hyprland-057-ipc`): v0.3.1 `src/config.rs` defaults `region.command` to `slurp -f '%o@%X,%Y,%W,%H'` (output-relative, PR #26). The setting stays, unchanged, for its absolute `slurp` path. Runtime region selection on a monitor away from the layout origin remains to be checked after activation. |
| `t3code-nightly-sea-patchelf` | 2026-11-15 | The patchelf 0.15.5 pin is gone: `t3` is now repacked on nixpkgs Node (`t3code-nightly-trusted-networks`), already links its libraries and is no longer patchelf'd; `autoPatchelf` runs on the native modules beside it with the default patchelf. |
| `openclaw-desktop-deep-link-wrapper`, `openclaw-desktop-remote-ssh-limitation`, `openclaw-desktop-asset-aware-updater`, `openclaw-tauri-binary-layout` | 2026-11-10 | Removed together with `packages/openclaw-desktop` (last selected 2026.11.1) and the OpenClaw gateway/node modules; OpenClaw is no longer used. |
| `zenpower-kbuild-module-install` | 2026-11-18 | Overlay removed: root `1a08097f` `pkgs/os-specific/linux/zenpower/default.nix` takes `kernelModuleMakeFlags` and installs through `modules_install` itself. Ceres, Pallas and Vesta toplevels and the Ceres modules tree build; booted `sensors` remains to be checked after activation. |
| `xanmod-tools-128bit-types-duplicate` | 2026-11-18 | Filter removed and `boot.kernelPackages = pkgs.linuxPackages_xanmod_latest` restored: root `1a08097f` lists only `bridge_stp_helper` and `request_key_helper` for XanMod main. The Ceres kernel derivation is identical before and after (`ypb429b8…-linux-xanmod-7.3.4.drv`). |
| `chatgpt-tpm2-tss-build-inputs` | 2026-11-18 | Override removed: llm-agents `aca6bfb2` `packages/chatgpt/unwrapped.nix` lists `openssl` and `tpm2-tss`. Ceres `llm-agents.chatgpt` and the Ceres/Pallas toplevels build; Remote Control pairing remains unchecked. |
| `cinny-desktop-gst-plugins` | 2026-11-18 | Override removed: root `1a08097f` gives Cinny gst-plugins base, good, bad and ugly. Ceres `cinny-desktop` and the Ceres/Pallas toplevels build; audio playback remains to be checked after activation. |
| `lk-jwt-service-aws-lc-inputs` | 2026-11-18 | Override removed: root `1a08097f` lists `aws-lc` and `pkg-config`. Vesta `lk-jwt-service` and toplevel build; the Element Call token check remains for deployment. |
| `nostr-rs-relay-system-jemalloc` | 2026-11-18 | Override removed: root `1a08097f` lists `rust-jemalloc-sys`. Vesta `nostr-rs-relay` and toplevel build; relay startup remains for deployment. |
| `presenterm-oniguruma-inputs` | 2026-11-18 | Override removed: root `1a08097f` lists `pkg-config` and `oniguruma`. Ceres `presenterm` (tests and version check) and the Ceres/Pallas/Vesta toplevels build. |
| `primp-system-library-inputs` | 2026-11-18 | `pythonPackagesExtensions` entry removed: root `1a08097f` lists `pkg-config`, `aws-lc` and `zstd-c`. Ceres `python3Packages.primp` (pytest and import check) and the toplevels build. |
| `llm-agents-hermes-nemo-relay-aws-lc`, `hermes-agent-exact-pin-relax` | 2026-11-18 | `llm-agents.hermes-agent` and `hermes-desktop` overrides removed: llm-agents `aca6bfb2` gives nemo-relay `pkg-config`, `aws-lc` and `zstd` (`packages/hermes-agent/package.nix` lines 83-88) and relaxes `markdown` and `prompt_toolkit` (lines 671-677). Ceres `llm-agents.hermes-agent` and `hermes-desktop` build; the interactive CLI remains unchecked. |
| `preview-share-picker-hyprland-057-ipc` | 2026-11-18 | Override removed: root `1a08097f` selects `hyprland-preview-share-picker` 0.3.1 with the same source hash. The dark wrapper and absolute `region.command` stay. Ceres/Pallas toplevels build; a ScreenCast request with Outputs/Windows thumbnails remains to be checked after activation. |
| `hex-serial-tests` | 2026-11-21 | Override removed: hex `96b4f365` (`nix/package.nix` lines 257-261) now sets `dontUseCargoParallelTests = true` itself. The unmodified `hex-3.4.0` (3020 passed, 0 failed) and both Ceres and Pallas toplevels build cleanly. |
| `hyprland-glaze-release-freeze` | 1544288d | The v0.56.1 pin and updater marker were already removed when `flake.nix` moved to Hyprland v0.57.x (currently `v0.57.2`/`11cbc6c5`, whose CMake accepts glaze without a version bound). Desktop toplevels build cleanly and Ceres runs Hyprland v0.57.2. |
| `tmux-sessionizer-session-target` | ea43ce72 | Removed together with `modules/home/terminal/tmux.nix`; tmux and `tmux-sessionizer` are no longer installed or configured on any host. |
| `portal-qt-theme-isolation` | 2026-11-24 | `UnsetEnvironment` (`QT_QPA_PLATFORMTHEME`, `QT_STYLE_OVERRIDE`) removed from `modules/nixos/desktop/wayland.nix`: selected `xdg-desktop-portal-hyprland` (`85450448`) uses `hyprtoolkit` with zero Qt libraries in its transitive closure and no references to either variable, and `share-picker.nix` uses GTK `hyprland-preview-share-picker`. Ceres and Pallas toplevels build cleanly; live screen-share check remains for deployment. |
| `t3code-antigravity-mcp-config` | 2026-12-05 | Removed `home.file` link and `t3codeAntigravityMcp` activation block from `modules/home/agents/antigravity.nix`: selected `t3code-nightly` (`0.1.14-nightly.20261205.5748`, present since `0.1.14-nightly.20261204.5690`) now includes `["config", "mcp_config.json"]` in `antigravityUserConfigFiles` (`linkAntigravityUserConfig`), symlinking the profile's `config/mcp_config.json` to `~/.gemini/config/mcp_config.json` itself (which collided with Home Manager's `checkLinkTargets` once `mcp-remote` bumped `0.17.2` → `0.17.4`). Ceres, Pallas and Vesta toplevels build and Juno1 evaluates cleanly; post-switch Antigravity thread Executor MCP check remains for deployment. |
