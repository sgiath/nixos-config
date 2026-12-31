# Runs the CrazyEgg home repository's bin/stream-watch every minute. It posts
# to the `infra` topic of the local ntfy server when the tracking stream gets
# close to its fixed capacity. The Datadog token expires after at most a year;
# the script reports that too.
{
  config,
  lib,
  osConfig,
  pkgs,
  ...
}:
let
  script = "${config.home.homeDirectory}/develop/crazyegg/home/bin/stream-watch";
in
{
  systemd.user.services.crazyegg-stream-watch = {
    Unit = {
      Description = "Watch the capacity of the CrazyEgg tracking stream";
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
            pkgs.jq
          ]
        }"
        "STREAM_WATCH_TOKEN_FILE=${osConfig.sops.secrets.crazyegg-datadog-metrics.path}"
      ];
      TimeoutStartSec = "2min";
    };
  };

  systemd.user.timers.crazyegg-stream-watch = {
    Unit.Description = "Watch the capacity of the CrazyEgg tracking stream every minute";
    Timer = {
      OnBootSec = "3min";
      OnUnitActiveSec = "1min";
      AccuracySec = "5s";
    };
    Install.WantedBy = [ "timers.target" ];
  };
}
