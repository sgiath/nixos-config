{ lib, ... }:
{
  imports = [
    ./aws.nix
    ./crazyegg.nix
  ];

  options.sgiath.work = {
    crazyegg.enable = lib.mkEnableOption "CrazyEgg home manager";
    crazyegg.warmCore.enable = lib.mkEnableOption "daily build of the primary core_v2 checkout that new worktrees are copied from";
    crazyegg.warp.enable = lib.mkEnableOption "Cloudflare WARP for CrazyEgg's Zero Trust network (the NixOS side runs the daemon and split DNS)";
  };
}
