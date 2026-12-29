# Runs the CrazyEgg home repository's bin/tracking-watch every minute. It posts
# to the `infra` topic of the local ntfy server when a region leaves the service
# under test. Remove it when that test ends.
{
  config,
  lib,
  pkgs,
  ...
}:
let
  script = "${config.home.homeDirectory}/develop/crazyegg/home/bin/tracking-watch";
in
{
  systemd.user.services.crazyegg-tracking-watch = {
    Unit = {
      Description = "Watch the CrazyEgg tracking test";
      ConditionPathExists = script;
    };
    Service = {
      Type = "oneshot";
      ExecStart = script;
      Environment = [
        "PATH=${
          lib.makeBinPath [
            pkgs.bash
            pkgs.coreutils
            pkgs.curl
            pkgs.gnugrep
          ]
        }"
      ];
      TimeoutStartSec = "3min";
    };
  };

  systemd.user.timers.crazyegg-tracking-watch = {
    Unit.Description = "Watch the CrazyEgg tracking test every minute";
    Timer = {
      OnBootSec = "3min";
      OnUnitActiveSec = "1min";
      AccuracySec = "5s";
    };
    Install.WantedBy = [ "timers.target" ];
  };
}
