{ config, ... }:
{
  imports = [
    ./btrfs-scrub.nix
    ./gpu-fan.nix
    ./hardware.nix
    ./health-stats.nix
    ./offsite-prune.nix
    ./qwen-image.nix
  ];

  networking.hostName = "ceres";

  home-manager.users.sgiath.imports = [ ./home ];

  sgiath = {
    enable = true;

    hardware.gpu = "amd";

    roles = {
      desktop.enable = true;
      gaming.enable = true;
    };
  };

  virtualisation.docker.enable = true;

  # Ceres sits on Vesta's LAN, so reach it directly: router hairpin NAT to
  # the public lighthouse address has stranded the tunnel on stale conntrack
  # entries. The public endpoint from the shared module stays as fallback.
  services.nebula.networks.sgiath = {
    staticHostMap =
      let
        vesta = config.sgiath.nebula.peers.vesta;
      in
      {
        ${vesta.ip4} = [ "192.168.1.2:4242" ];
        ${vesta.ip6} = [ "192.168.1.2:4242" ];
      };
    settings.preferred_ranges = [ "192.168.1.0/24" ];
  };

  services = {
    llama-cpp.enable = true;
    # Off to leave the GPU's VRAM to llama.cpp; qwen-image.nix keeps its setup.
    comfyui.enable = false;

    # Minute-by-minute CPU, memory and I/O history (`sar`), to match a desktop freeze to its
    # cause after the fact; the default collects every 10 minutes. `-S XDISK` adds per-disk,
    # partition and filesystem activity (`sar -d`, `sar -F`), which sadc skips by default.
    # It is set in /etc/sysconfig/sysstat (sourced by sa1) rather than collect-args alone so
    # sysstat.service (`sa1 --boot`) also writes the XDISK header when creating the day's saDD.
    sysstat = {
      enable = true;
      collect-frequency = "*:*:00";
      collect-args = "1 1";
    };
  };

  # Persist MCE/MCA, EDAC and PCIe AER hardware errors in SQLite across abrupt resets.
  hardware.rasdaemon.enable = true;

  environment.etc."sysconfig/sysstat".text = ''
    SADC_OPTIONS="-S XDISK"
  '';

  # Build-signing key for closures pushed to the servers; the public half is
  # secrets/ceres-cache.pub.
  sops.secrets.nix-signing-key = {
    sopsFile = ../../secrets/ceres-signing.yaml;
    key = "nix-signing-key";
    mode = "0400";
    restartUnits = [ "nix-daemon.service" ];
  };

  nix.settings.secret-key-files = [ config.sops.secrets.nix-signing-key.path ];

  # The firmware reports the placeholder "System Serial Number", so CrazyEgg
  # approves Ceres by a device certificate instead (device ID
  # 01a1eb4d-8970-14ea-b5f3-a67ac54426e9, signed by their WARP device CA).
  sops.secrets = {
    crazyegg_warp_client_certificate = {
      sopsFile = ../../secrets/ceres.yaml;
      restartUnits = [ "cloudflare-warp.service" ];
    };
    crazyegg_warp_client_key = {
      sopsFile = ../../secrets/ceres.yaml;
      restartUnits = [ "cloudflare-warp.service" ];
    };
  };
  services.cloudflare-warp.clientCertificate = {
    certificate = config.sops.secrets.crazyegg_warp_client_certificate.path;
    key = config.sops.secrets.crazyegg_warp_client_key.path;
  };
}
