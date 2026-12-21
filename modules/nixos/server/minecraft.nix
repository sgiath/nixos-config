{
  config,
  lib,
  pkgs,
  ...
}:
{
  config = lib.mkIf config.sgiath.roles.server.enable {
    environment.systemPackages = [ pkgs.zulu25 ];

    # The archived family world keeps its dedicated owner.
    users.groups.minecraft-family = { };
    users.users.minecraft-family = {
      isSystemUser = true;
      group = "minecraft-family";
      home = "/data/minecraft/family";
    };
    systemd.tmpfiles.rules = [
      "d /data/minecraft/family 0750 minecraft-family minecraft-family -"
      "Z /data/minecraft/family - minecraft-family minecraft-family -"
    ];
  };
}
