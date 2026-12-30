{
  config,
  pkgs,
  ...
}:
{
  home = {
    packages = with pkgs; [
      texliveMedium
      # lmstudio
      # davinci-resolve-studio
      whisper-cpp-vulkan
      pkgs.sgiath.katrain
    ];

    sessionVariables = {
      # cd ~/.local/share/whisper-cpp && whisper-cpp-download-ggml-model large-v3-turbo
      WHISPER_MODEL = "${config.xdg.dataHome}/whisper-cpp/ggml-large-v3-turbo.bin";
    };
  };

  # The JetKVM (kvm-ceres) captures HDMI-A-1 at 1080p60. Mirroring DP-1 there
  # adds no desktop area and leaves DP-1's mode alone; Hyprland scales it to
  # 1920x540. Use the KVM's relative mouse: an absolute one maps onto all
  # three monitors.
  wayland.windowManager.hyprland.settings.monitor = [
    {
      output = "HDMI-A-1";
      mode = "1920x1080@60";
      position = "auto";
      scale = 1;
      mirror = "DP-1";
      vrr = 0;
    }
  ];

  sgiath.programs.blender.enable = false;

  sgiath.work.crazyegg = {
    enable = true;
    warp.enable = true;
    warmCore.enable = true;
    visitorStateStore.enable = true;
  };

  sgiath.desktop = {
    quickshell = {
      live = true;
      # DP-1 is the main screen; DP-2 is Slack's, edge to edge.
      mainOutput = "DP-1";
      ignoredOutputs = [ "DP-2" ];
      pinned = [
        "chromium-browser"
        "google-chrome"
        "firefox"
        "dev.zed.Zed"
      ];
    };
    wallpaper = ../../../modules/home/desktop/wallpapers/massier.jpg;
  };

  services = {
    davinci-resolve-mcp.enable = false;
    herdr-server.enable = true;
    # Settings changed in its UI (http://127.0.0.1:8787) override these.
    auto-review = {
      enable = true;
      repos."github:CrazyEggInc/ce" = {
        checkout = "${config.home.homeDirectory}/develop/crazyegg/core_v2";
        t3Project = "b93517b9-48bf-45d6-9e22-cb115a60f90f";
        context = builtins.readFile ./auto-review/ce.md;
      };
    };
    t3code = {
      enable = true;
      channel = "nightly";
    };
  };

  stylix = {
    fonts.sizes = {
      applications = 10;
      desktop = 10;
      popups = 10;
      terminal = 10;
    };

    # I want my editor to be a bit bigger
    targets.zed.fonts.override = {
      sizes = {
        applications = 12;
        desktop = 12;
      };
    };
  };
}
