{ config, lib, ... }:
{
  config = lib.mkIf config.sgiath.agents.enable {
    programs.cursor.enable = true;
  };
}
