let
  timeline = path: {
    SUBVOLUME = path;
    TIMELINE_CREATE = true;
    TIMELINE_CLEANUP = true;
    TIMELINE_LIMIT_HOURLY = 24;
    TIMELINE_LIMIT_DAILY = 7;
    TIMELINE_LIMIT_WEEKLY = 4;
    TIMELINE_LIMIT_MONTHLY = 0;
    TIMELINE_LIMIT_YEARLY = 0;
  };
in
{
  services.btrfs.autoScrub = {
    enable = true;
    fileSystems = [ "/" ];
    interval = "monthly";
  };

  services.snapper = {
    snapshotInterval = "hourly";
    cleanupInterval = "1h";
    configs = {
      root = timeline "/";
      home = timeline "/home";
    };
  };

  systemd.tmpfiles.rules = [
    "z /.snapshots 0700 root root -"
    "z /home/.snapshots 0700 root root -"
  ];
}
