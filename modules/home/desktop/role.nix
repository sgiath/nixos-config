{
  config,
  lib,
  pkgs,
  ...
}:
let
  terminalCommand = lib.getExe pkgs.kitty;
in
{
  config = lib.mkIf config.sgiath.roles.desktop.enable {
    home.packages = with pkgs; [
      xterm
      vlc
      kdePackages.okular
      libwacom
      appimage-run
      yubikey-manager
    ];

    # Launch once per graphical session, never during Home Manager activation.
    # DefaultDependencies=false avoids the implicit Before=timers.target ->
    # basic.target -> graphical-session.target ordering cycle with After=.
    systemd.user.timers.kitty = {
      Unit = {
        Description = "Launch Kitty at login";
        DefaultDependencies = false;
        Conflicts = [ "shutdown.target" ];
        Before = [ "shutdown.target" ];
        PartOf = [ "graphical-session.target" ];
        After = [ "graphical-session.target" ];
        RefuseManualStart = true;
      };
      Timer = {
        OnActiveSec = "1s";
        AccuracySec = "1s";
      };
      Install.WantedBy = [ "graphical-session.target" ];
    };

    systemd.user.services.kitty = {
      Unit = {
        Description = "Kitty terminal";
        X-SwitchMethod = "keep-old";
        PartOf = [ "graphical-session.target" ];
        After = [ "graphical-session.target" ];
      };
      Service = {
        # Distinct app id so only this instance opens on the terminal special workspace.
        ExecStart = "${terminalCommand} --class kitty-login";
        Slice = "app.slice";
      };
    };

    wayland.windowManager.hyprland.settings = {
      bind = [
        {
          _args = [
            "SUPER + Return"
            (lib.generators.mkLuaInline "hl.dsp.exec_cmd(${builtins.toJSON terminalCommand})")
          ];
        }
      ];
      window_rule = [
        {
          match.class = "kitty-login";
          workspace = "special:terminal silent";
        }
      ];
    };

    services = {
      udiskie.enable = true;
    };

    programs = {
      noctalia.enable = true;
      quickshell.enable = true;

      # terminals
      alacritty.enable = true;
      kitty = {
        enable = true;
        settings.auto_reload_config = -1;
      };
      wezterm.enable = true;
      ghostty.enable = true;

      # utils
      hex.enable = true;
      pandoc.enable = true;
      # Share the YubiKey CCID interface with pcscd (enabled by the desktop NixOS role).
      # GnuPG's PC/SC backend logs `pcsc_list_readers failed` every second when
      # no card is inserted (~30 MiB / 420k lines/week), and systemd does not
      # support LogFilterPatterns= on per-user units.
      gpg.scdaemonSettings = {
        disable-ccid = true;
        log-file = "/dev/null";
      };
      obs-studio = {
        enable = true;
        plugins = with pkgs.obs-studio-plugins; [
          obs-backgroundremoval
        ];
      };

      obsidian = {
        enable = true;
        cli.enable = true;
      };
    };

    sgiath.programs = {
      audio.enable = true;
      bitcoin.enable = true;
      chat.enable = true;
      editors.enable = true;
      email.enable = true;
      browsers.enable = true;
    };

    xdg.desktopEntries."vue" = {
      name = "Visual Unederstanding Environment";
      genericName = "VUE";
      exec = "${lib.getExe pkgs.vue}";
    };
  };
}
