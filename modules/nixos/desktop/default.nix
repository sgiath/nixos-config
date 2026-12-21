{ config, lib, ... }:
{
  imports = [
    ./audio.nix
    ./bluetooth.nix
    ./printing.nix
    ./stylix.nix
    ./wayland.nix
  ];

  options.sgiath.roles.desktop.enable = lib.mkEnableOption "graphical workstation role";

  config = lib.mkIf config.sgiath.roles.desktop.enable {
    home-manager.users.sgiath.sgiath.roles.desktop.enable = true;
    services.pcscd.enable = true;
    # Lingering user sessions poll pcscd while seat0 sits at greetd; keep
    # Polkit's active-seat restriction intact but drop the 1/s rejection spam.
    systemd.services.pcscd.serviceConfig.LogFilterPatterns =
      "~IsClientAuthorized.*NOT authorized for action: access_pcsc|Rejected unauthorized PC/SC client";
    # Proton Mail Bridge self-signed CA for 127.0.0.1. aerc uses the
    # system bundle; `trust anchor` does not persist on NixOS.
    security.pki.certificateFiles = [ ./protonmail-bridge.crt ];
    # CLIProxyAPI's management key for the Quickshell usage panel
    # (modules/home/desktop/usage-collector), which reads account limits
    # through it. sgiath already has passwordless sudo on Vesta, so this
    # grants nothing new.
    sops.secrets.cliproxyapi_management = {
      owner = "sgiath";
      mode = "0400";
    };
  };
}
