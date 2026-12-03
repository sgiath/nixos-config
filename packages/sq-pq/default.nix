{ sequoia-sq }:
# nixpkgs 27.05 builds sq against Nettle 3.10, which has no ML-DSA or ML-KEM:
# `sq key generate --cipher-suite mldsa65-ed25519` fails there with
# "Unsupported public key algorithm". OpenSSL 3.5 has both. Remove this
# package once the nixpkgs sequoia-sq generates such a key.
sequoia-sq.overrideAttrs (_: {
  cargoBuildNoDefaultFeatures = true;
  cargoBuildFeatures = [ "crypto-openssl" ];
  cargoCheckNoDefaultFeatures = true;
  cargoCheckFeatures = [ "crypto-openssl" ];
})
