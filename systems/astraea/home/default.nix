{
  config,
  lib,
  ...
}:
{
  services.t3code = {
    enable = true;
    channel = "nightly";
  };

  sgiath.work.crazyegg = {
    enable = true;
    warp.enable = true;
  };

  sgiath.desktop.wallpaper = ../../../modules/home/desktop/wallpapers/massier.jpg;

  wayland.windowManager.hyprland.settings = {
    config.input.touchdevice.output = "eDP-1";

    monitor = lib.mkForce [
      {
        output = "eDP-1";
        mode = "preferred";
        position = "0x0";
        scale = 2;
      }
      {
        output = "";
        mode = "preferred";
        position = "auto";
        scale = "auto";
      }
    ];

    workspace_rule = lib.mkForce (
      [
        {
          workspace = "s[true]";
          gaps_out = {
            top = 100;
            right = 180;
            bottom = 100;
            left = 180;
          };
        }
      ]
      ++
        lib.imap1
          (
            id: name:
            {
              workspace = toString id;
              monitor = "eDP-1";
              default = id == 1;
              persistent = true;
            }
            // lib.optionalAttrs (name != null) { default_name = name; }
            // lib.optionalAttrs (id == 10) {
              gaps_in = 0;
              gaps_out = 0;
              no_border = true;
            }
          )
          [
            "t3 code"
            "personal"
            "crazyegg"
            null
            null
            null
            null
            "firefox"
            "email"
            "comm"
          ]
    );
  };

  xdg.desktopEntries = {
    wifi = {
      name = "Wi-Fi";
      exec = "${lib.getExe config.programs.kitty.package} -e nmtui-connect";
      icon = "network-wireless";
      categories = [ "Network" ];
    };
    hotel-login = {
      name = "Hotel login";
      exec = lib.concatStringsSep " " [
        (lib.getExe config.programs.chromium.finalPackage)
        "--user-data-dir=${config.xdg.dataHome}/captive-portal-browser"
        "http://neverssl.com"
      ];
      icon = "web-browser";
      categories = [ "Network" ];
    };
  };
}
