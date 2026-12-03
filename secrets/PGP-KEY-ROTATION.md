# PGP key rotation

Written 2026-12-03, after the NSA advisory that flags Ed25519 and Curve25519. Every command below was run
against throwaway keys with GnuPG 2.4.9 and `sq` 1.5.1 on that day; recheck the "Why two parts" facts before
relying on them much later.

Current key: `B1663624D093688ED5C3296B70F9C7DE34CB3BC8`, a version 4 key with an Ed25519 primary (certify), Ed25519
signing and authentication subkeys and a cv25519 encryption subkey, all from 2019.

## Why two parts

An OpenPGP identity is the fingerprint of the primary key. Subkeys can be replaced under it; the primary key's
algorithm cannot change.

- **Same identity:** only subkeys change, and for the tools that use the key daily only to classical algorithms.
  GnuPG 2.4.9 has no post-quantum algorithm, so Part 1 moves the encryption subkey off Curve25519 to P-384, which
  the advisory accepts as an interim. `sq key subkey add` refuses a post-quantum subkey on a version 4 key
  ("can't use algorithms for v4 keys", sequoia-sq work item 666), but a standard ML-KEM-768 + X25519 subkey can
  be attached by generating a throwaway "donor" key and running `sq key subkey bind`
  (<https://max.pm/posts/gpg-sq-compat/>; tested here). GnuPG 2.4.9 then lists it as `unknown_35` and keeps
  using the classical subkey, and `sq` encrypts to both subkeys, so this only helps senders who use Sequoia and
  only once the classical subkey has expired.
- **Post-quantum identity:** RFC 9980 signatures (ML-DSA) exist only on version 6 keys, so this is a new primary
  key with a new fingerprint. Part 2 creates it and has the old key certify it. Do that while a signature from
  the old key still proves something: once Ed25519 signatures can be forged, the old key can no longer vouch for
  anything.
- **Daily use stays on the old key for now.** GnuPG 2.4.9 cannot even import a version 6 key ("Invalid packet"),
  so git signing, gpg-agent's SSH support, sops and the mail client cannot use the new one. Part 3 lists what to switch
  once they can.

### What GnuPG 2.5 would change

Tested on the same day with upstream 2.5.24 built from the nixpkgs recipe without its patches; nixpkgs
(`nixos-unstable` and `master`) still ships 2.4.9 with the FreePG patches and has no 2.5 attribute.

- It still does not import a version 6 key, with or without `--allow-9980`, and has no post-quantum signatures.
  Parts 2 and 3 are unchanged.
- It can add a post-quantum **encryption** subkey to the current key, keeping the identity:
  `gpg --quick-add-key $FPR pqc encr 2y` (LibrePGP Kyber-768) or
  `gpg --allow-9980 --quick-add-key $FPR mlk768 encr 2y` (ML-KEM-768 + X25519). That would replace Part 1.
- Both subkeys are version 5 packets, which only GnuPG 2.5 reads. `sq` skips them and encrypts to the classical
  subkey; GnuPG 2.4.9 lists them as `unknown_8`/`unknown_35` and keeps working with the other subkeys.
- sops uses the new subkey after `sops rotate -i` when `gpg` on `PATH` is 2.5, and from then on GnuPG 2.4.9
  cannot decrypt that file. Every machine that edits secrets must run 2.5 first.

## Part 1: P-384 encryption subkey under the current identity

Protects mail and sops data encrypted to you from now on. Old ciphertext stays readable by whoever breaks the
old subkey.

```bash
FPR=B1663624D093688ED5C3296B70F9C7DE34CB3BC8
OLD_ENC=405BFA059797F310F992DA293C8E42FF88E3E677

gpg --quick-add-key $FPR nistp384 encr 2y
gpg --quick-set-expire $FPR 1d $OLD_ENC      # senders stop using the cv25519 subkey; it still decrypts
gpg --list-keys $FPR                         # expect: sub nistp384 [E], and cv25519 [E] with an expiry
```

Then publish the changed public key everywhere it is pinned:

1. `gpg --armor --export $FPR`, and replace the "personal" block in `modules/home/terminal/gpg.nix`.
2. Re-wrap the sops data keys to the new subkey, once per file under `secrets/`:
   `nix develop -c sops rotate -i secrets/<file>.yaml`. `sops updatekeys` does nothing here ("already up to
   date"), because the recipient fingerprint in `.sops.yaml` has not changed. Then
   `nix develop -c sops decrypt secrets/secrets.yaml >/dev/null` must still work.
3. WKD: export the key into the `sgiath.dev` repository and deploy it.
4. GitHub, GitLab and sourcehut only verify signatures, so they need no update for an encryption subkey.
5. Back up the secret key again (`gpg --export-secret-keys --armor $FPR`); `burn-iso` does this for the
   installer USB.

In two years, extend the subkey: `gpg --quick-set-expire $FPR 2y <P-384 subkey fingerprint>`.

## Part 2: new post-quantum identity, certified by the old key

Needs `sq` built on OpenSSL (the nixpkgs build uses Nettle, which has no ML-DSA):

```bash
nix shell ~/nixos#sq-pq
sq version          # must say: with cryptographic backend OpenSSL
```

1. **Generate the key** (ML-DSA-65 + Ed25519 signing, ML-KEM-768 + X25519 encryption). `sq` asks for a
   password; the key expires in three years unless `--expiration` says otherwise.

   ```bash
   sq key generate --own-key --profile rfc9580 --cipher-suite mldsa65-ed25519 \
     --name sgiath --email sgiath@sgiath.dev --rev-cert ~/sgiath-pq.rev
   sq cert list --cert-email sgiath@sgiath.dev      # note the 64-character fingerprint
   OLD=B1663624D093688ED5C3296B70F9C7DE34CB3BC8
   NEW=<64-character fingerprint>
   ```

2. **Let the old key certify the new one.** GnuPG cannot do this (it cannot read the new key), so `sq` needs a
   temporary copy of the old secret key.

   ```bash
   gpg --export-secret-keys $OLD | sq key import
   sq pki vouch add --certifier $OLD --cert $NEW --all
   sq key delete --cert $OLD                         # remove the temporary copy
   sq key list | grep -c $OLD                        # expect 0
   ```

   Do **not** run the reverse (`--certifier $NEW --cert $OLD`): a version 6 certification attached to the old
   key makes GnuPG 2.4.9 reject the whole old key with "packet(2) with unknown version 6 … Invalid keyring".

3. **Write and sign a transition statement** with both keys, as two detached signatures (a single cleartext
   message signed by a version 4 and a version 6 key does not verify).

   ```bash
   printf 'On %s I, sgiath, start replacing OpenPGP key\n%s\nwith\n%s\n' "$(date -I)" $OLD $NEW > transition.txt
   gpg --armor --detach-sign -u $OLD -o transition.txt.old.asc transition.txt
   sq sign --signer $NEW --signature-file transition.txt.new.sig transition.txt
   ```

4. **Check it as a stranger would**, trusting only the old key:

   ```bash
   sq cert export --cert $NEW > sgiath-pq.cert.pgp
   export SEQUOIA_HOME=$(mktemp -d)
   gpg --export $OLD | sq cert import
   sq cert import sgiath-pq.cert.pgp
   sq --trust-root $OLD pki authenticate --cert $NEW --email sgiath@sgiath.dev   # expect [ ✓ ]
   sq verify --signer $NEW --signature-file transition.txt.new.sig transition.txt # 1 authenticated signature
   unset SEQUOIA_HOME
   gpg --verify transition.txt.old.asc transition.txt                             # Good signature
   ```

5. **Publish and timestamp.** Commit `sgiath-pq.cert.pgp`, `transition.txt` and both signatures to the
   `sgiath.dev` repository and link them from the site. The public commit date is the evidence that the old key
   vouched for the new one before anyone could forge it. Keep WKD on the old key: a GnuPG client that fetches a
   version 6 key fails the import.

6. **Back up.** The new secret key lives only in `~/.local/share/sequoia`, which `burn-iso` does not export:

   ```bash
   sq key export --cert $NEW > sgiath-pq.secret.pgp     # still password-protected; store offline
   ```

   Store `~/sgiath-pq.rev` offline too, separately from the secret key.

## Part 3: switching daily use to the new key

Not possible yet. Each item moves when the named tool accepts a version 6 ML-DSA key:

| Use                          | Pinned in                                                                                                                                                      | Waiting for                                                                                 |
| ---------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| git commit signing           | `modules/home/terminal/git.nix` (`signingKey`), GitHub/GitLab/sourcehut account keys                                                                           | `gpg` (or a `gpg.program` replacement) that signs with the key, and the forges verifying it |
| SSH login                    | `modules/home/terminal/gpg.nix` (`sshKeys` keygrip), `modules/home/terminal/ssh.nix` (`personal_pgp.pub`), `modules/nixos/common/account.nix` (authorized key) | Nothing in PGP: use a native `ssh-mldsa44-ed25519` key instead                              |
| sops administrator recipient | `.sops.yaml` (`&sgiath`)                                                                                                                                       | Nothing in PGP: use a post-quantum age key instead                                          |
| Mail signing and encryption  | `modules/home/programs/email.nix`, `modules/home/terminal/gpg.nix` (`default-key`, `trusted-key`, public key block)                                            | GnuPG importing version 6 keys                                                              |
| Key discovery                | WKD in the `sgiath.dev` repository                                                                                                                             | Correspondents' clients reading version 6 keys                                              |

The SSH and sops rows are tracked in
`.agents/notes/proposed/architecture/2026-12-03-post-quantum-migration.md`.

When the last row has moved, revoke the old key as superseded and publish the revocation:

```bash
OLD=B1663624D093688ED5C3296B70F9C7DE34CB3BC8
gpg --output revoke-old.asc --gen-revoke $OLD      # reason 1: key is superseded
gpg --import revoke-old.asc
gpg --armor --export $OLD                          # publish wherever the old key was published
```
