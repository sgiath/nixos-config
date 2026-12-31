{
  imports = [
    ./crazyegg.nix
    ./stream-watch.nix
    ./tracking-watch.nix
  ];

  # Same CrazyEgg development environment as Ceres; the desktop apps stay behind
  # the desktop role.
  sgiath.work.crazyegg.enable = true;
  sgiath.work.crazyegg.warmCore.enable = true;

  services.t3code = {
    enable = true;
    channel = "nightly";
  };
}
