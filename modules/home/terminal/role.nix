{
  config,
  lib,
  pkgs,
  ...
}:
{
  config = lib.mkIf config.sgiath.roles.terminal.enable {
    home.packages = with pkgs; [
      coreutils-prefixed
      usbutils
      iputils
      lsof
      mprocs
      presenterm
      rclone
      magic-wormhole
      jq

      openssl
      yt-dlp
      railway
      devenv

      exiftool
      multitail

      gnumake
    ];

    sgiath = {
      agents.enable = true;
    };

    programs = {
      git.enable = true;
      gpg.enable = true;
      neovim = {
        enable = true;
        withPython3 = false;
        withRuby = false;
      };
      ssh.enable = true;
      starship.enable = true;
      zsh.enable = true;
      ripgrep.enable = true;

      # install zed-server even in terminal environment
      zed-editor = {
        enable = true;
        installRemoteServer = true;
      };
    };

    services = {
      podman.enable = true;
    };
  };
}
