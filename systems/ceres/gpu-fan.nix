# Fan curve and power cap for the RX 6950 XT. Under sustained 332 W load the
# hotspot reached 97-98 C with an 8-12 C edge delta even at ~94% fan speed
# (cooler/chassis heat saturation rather than TIM contact). Capping PPT at the
# driver's 298 W minimum and reaching full fan speed by 88 C keeps the hotspot
# below the 95 C critical throttle threshold.
#
# LACT keys a GPU by its PCI IDs and slot (`1002:73A5-1DA2:D440-0000:3f:00.0`),
# and Ceres's GPU bus number moves when PCIe devices or BIOS settings change
# (0000:41 before 2026-11-20, 0000:3f since). The config is therefore written
# at every daemon start with the slot the amdgpu driver is bound to.
{ lib, pkgs, ... }:
let
  # A hand-written template: LACT parses curve keys as integers, and a YAML
  # generator would quote them as strings.
  template = pkgs.writeText "lact-config.yaml" ''
    version: 7
    daemon:
      log_level: info
      admin_group: wheel
      disable_clocks_cleanup: false
    apply_settings_timer: 5
    gpus:
      '@GPU_ID@':
        power_cap: 298
        fan_control_enabled: true
        fan_control_settings:
          mode: curve
          static_speed: 0.5
          temperature_key: junction
          interval_ms: 500
          curve:
            50: 0.3
            65: 0.4
            75: 0.6
            82: 0.85
            88: 1.0
          spindown_delay_ms: 5000
          change_threshold: 2
  '';

  writeConfig = pkgs.writeShellApplication {
    name = "lact-write-config";
    runtimeInputs = [
      pkgs.coreutils
      pkgs.gnused
    ];
    text = ''
      devices=(/sys/bus/pci/drivers/amdgpu/0000:*)
      if [[ ''${#devices[@]} -ne 1 || ! -e "''${devices[0]}" ]]; then
        echo "expected exactly one device bound to amdgpu, found: ''${devices[*]}" >&2
        exit 1
      fi
      id="" subsys="" slot=""
      while IFS='=' read -r key value; do
        case "$key" in
          PCI_ID) id="$value" ;;
          PCI_SUBSYS_ID) subsys="$value" ;;
          PCI_SLOT_NAME) slot="$value" ;;
        esac
      done < "''${devices[0]}/uevent"
      if [[ "$id" != "1002:73A5" || "$subsys" != "1DA2:D440" ]]; then
        echo "amdgpu device $slot is $id/$subsys, not the RX 6950 XT (1002:73A5/1DA2:D440) this curve is for" >&2
        exit 1
      fi
      sed "s|@GPU_ID@|$id-$subsys-$slot|" ${template} > "$RUNTIME_DIRECTORY/config.yaml"
    '';
  };
in
{
  services.lact.enable = true;

  systemd.services.lactd = {
    restartTriggers = [ template ];
    environment.LACT_DAEMON_CONFIG_DIR = "/run/lact";
    serviceConfig = {
      RuntimeDirectory = "lact";
      ExecStartPre = lib.getExe writeConfig;
    };
  };
}
