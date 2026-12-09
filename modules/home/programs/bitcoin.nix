{
  config,
  lib,
  pkgs,
  inputs,
  ...
}:
let
  bisqPkg = inputs.btc-clients.packages.${pkgs.stdenv.hostPlatform.system}.bisq;
  # btc-clients-nix passes removed nixpkgs `libz` (dropped in nixpkgs#597089,
  # 2026-12-04) instead of `zlib` to its bisq derivation. Remove once upstream
  # switches to `zlib`; see UPSTREAM-WORKAROUNDS.md#btc-clients-bisq-libz.
  bisq =
    if (bisqPkg ? override) && ((lib.functionArgs bisqPkg.override) ? libz) then
      bisqPkg.override { libz = pkgs.zlib; }
    else
      bisqPkg;
in
{
  config = lib.mkIf config.sgiath.programs.bitcoin.enable {
    home.packages = [
      bisq
      pkgs.trezor-suite
      pkgs.trezor-udev-rules
    ];
  };
}
