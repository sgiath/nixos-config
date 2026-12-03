# Agent Note: Post-quantum migration of what is still classical

Status: proposed

## Problem

The NSA advisory of 2026-12-02 ("Immediate Actions to Push Toward Post-Quantum") flags EdDSA and every elliptic
curve other than P-384/P-521 for inventory, after AI companies disclosed discoveries that affect "some
cryptography currently in use". No break is public, but the reading that 256-bit curves (Curve25519, P-256,
secp256k1) are weaker than assumed is plausible, and traffic or ciphertext recorded today could be decrypted
later if that weakness is confirmed.

On 2026-12-03 the parts with a drop-in replacement were moved: SSH key exchange (OpenSSH defaults,
`mlkem768x25519-sha256` first), SSH host authentication of Ceres, Vesta and Hygiea (`ssh-mldsa44-ed25519`),
nginx (TLS 1.3 only) and ACME certificates (P-384). These remain on 256-bit curves:

- **sops.** Every file under `secrets/` wraps its data key to the administrator's cv25519 PGP subkey and to
  X25519 age recipients derived from the hosts' Ed25519 SSH keys. `sgiath/nixos-config` is public, so the
  ciphertext, including the Nebula CA key and Ceres's build-signing key, is already collectable.
- **Nebula.** Certificates and the handshake use Curve25519; Nebula 1.12 offers only P-256 as an alternative.
  The overlay is the only authentication of the overlay-only services (`sgiath.nebula.services`).
- **Pallas's SSH host key** is still pinned as Ed25519 in `modules/nixos/common/security.nix`: the host was
  offline, so its ML-DSA host key could not be read.
- **SSH user and service keys.** sgiath's key is the Ed25519 authentication subkey of the PGP key, served by
  gpg-agent, which cannot hold an ML-DSA key. `restic-prune@ceres` and `nebula-manager@ceres` are Ed25519 keys
  stored in sops.
- **The PGP identity** (Ed25519 primary, cv25519 encryption subkey). `secrets/PGP-KEY-ROTATION.md` records what
  the packaged tools can and cannot do.
- **Protocol-fixed keys**: Nix store signatures (Ed25519), Matrix, Nostr and Bitcoin (secp256k1), Yggdrasil,
  Tor, DNSSEC on Cloudflare (P-256). Nothing local changes these.
- **TLS fallbacks.** nginx still accepts `X25519`, `P-256` and `P-384` key exchange for clients without ML-KEM
  (federating Matrix servers on OpenSSL older than 3.5), and no public CA issues ML-DSA certificates.

## Proposal

1. **sops on post-quantum age recipients.**
   - Each host gets a native hybrid key (`age-keygen -pq`, recipient `age1pq1…`) in a root-only file, loaded with
     `sops.age.keyFile`; `sops.age.sshKeyPaths` goes away. `live-install`, `pallas/reinstall.sh`,
     `hygiea/INSTALL.md` and `juno1/HANDOFF.md` generate that key instead of deriving a recipient from the SSH
     host key.
   - The administrator recipient becomes a post-quantum age identity instead of the PGP key, including for
     `nebula-ca.yaml`.
   - Remove every PGP and `age1…` (X25519) recipient from `.sops.yaml`, then `sops updatekeys` each file.
   - Rotate every secret value afterwards. The old ciphertext stays in the public git history, so changing
     recipients protects only values written after the change.
2. **Pallas**: when it is online, save `/etc/ssh/ssh_host_mldsa44_ed25519_key.pub` as
   `secrets/pallas-ssh-host.pub` and add it to `pqHosts` in `modules/nixos/common/security.nix`.
3. **SSH user key**: an `ssh-mldsa44-ed25519` key for sgiath's own hosts, served by an agent that can hold it
   (OpenSSH's `ssh-agent`; gpg-agent's SSH support cannot). Keep the Ed25519 key for GitHub, GitLab and
   sourcehut until they accept the new type.
4. **Service keys**: regenerate `restic-prune@ceres` and `nebula-manager@ceres` as `ssh-mldsa44-ed25519`.
5. **Nebula**: move when upstream ships a post-quantum handshake. If that does not come, either give the
   overlay-only services their own authentication or replace the overlay (WireGuard with a Rosenpass-fed
   pre-shared key is the open-source option that exists today).
6. **PGP**: follow `secrets/PGP-KEY-ROTATION.md`.

## Alternatives considered

- **Adding post-quantum recipients beside the classical ones.** The data key would still be wrapped to X25519,
  so nothing is gained until the classical recipients are removed.
- **Making the repository private.** It stops new collection but not the copies that already exist, so the
  values still need rotating.
- **A PGP post-quantum recipient for sops.** sops calls `gpg`, and GnuPG 2.4.9 has no post-quantum algorithm;
  GnuPG 2.5's Kyber keys follow LibrePGP, not RFC 9980, and are not in nixpkgs.
- **Requiring `X25519MLKEM768` in nginx.** Matrix federation and other clients on older TLS libraries would
  fail; the hybrid is already preferred when the client offers it.

## Acceptance criteria

- No file under `secrets/` lists a PGP recipient or an `age1…` recipient that is not `age1pq1…`.
- Each host activates with only its post-quantum age key present (sops-nix links age 1.3.1 and sops 3.13.3
  encrypts and decrypts for `age1pq1…` recipients; `sops-install-secrets` itself is untested with one, so
  prove it on one host first).
- Every secret value has a creation date after the recipient change.
- `ssh -v pallas true` from another host reports `kex: host key algorithm: ssh-mldsa44-ed25519`.

## Risks

- A post-quantum host key cannot be re-derived from the SSH host key. Losing the key file means re-encrypting
  from the administrator identity, which therefore needs an offline backup.
- In every hybrid used here (ML-KEM-768 with X25519, ML-DSA-44 with Ed25519) the classical half is the one in
  doubt, so security rests on the lattice half alone if that doubt is confirmed.
