{
  config,
  lib,
  pkgs,
  ...
}:
let
  inherit (pkgs) hokum;
  unit = "${hokum}/share/systemd/user/hokum.service";

  # Hokum saves its settings window and `hokum dnd` into config.kdl by
  # replacing the file, so the file belongs to Hokum: seeded once, never
  # managed. Changing this seed does not touch an existing config.
  seed = pkgs.writeText "hokum-config.kdl" ''
    // Seeded by Home Manager on first activation; Hokum edits it from here on.
    behaviour {
        check-for-updates #false
    }
  '';
in
{
  config = lib.mkIf config.sgiath.roles.desktop.enable {
    home.packages = [ hokum ];

    # Lets the bus start the unit if a notification arrives while it is down.
    xdg.dataFile."dbus-1/services/app.hokum.Notifications.service".source =
      "${hokum}/share/dbus-1/services/app.hokum.Notifications.service";

    xdg.configFile = {
      "systemd/user/hokum.service".source = unit;
      "systemd/user/${config.wayland.systemd.target}.wants/hokum.service".source = unit;
    };

    home.activation.seedHokumConfig = config.lib.dag.entryAfter [ "writeBoundary" ] ''
      hokumConfig=${lib.escapeShellArg "${config.xdg.configHome}/hokum/config.kdl"}
      if [[ ! -e $hokumConfig && ! -L $hokumConfig ]]; then
        run mkdir -p "$(dirname "$hokumConfig")"
        run install -m 644 ${seed} "$hokumConfig"
      fi
    '';
  };
}
