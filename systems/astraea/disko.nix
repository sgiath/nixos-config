{ lib, ... }:
{
  disko.devices.disk.main = {
    device = "/dev/nvme0n1";
    type = "disk";
    content = {
      type = "gpt";
      partitions = {
        esp = {
          priority = 1;
          label = "astraea-boot";
          size = "1G";
          type = "EF00";
          content = {
            type = "filesystem";
            format = "vfat";
            mountpoint = "/boot";
            mountOptions = [ "umask=0077" ];
          };
        };
        swap = {
          priority = 2;
          label = "astraea-swap";
          size = "72G";
          type = "8200";
          content = {
            type = "swap";
            resumeDevice = true;
          };
        };
        root = {
          label = "astraea-root";
          size = "100%";
          content = {
            type = "btrfs";
            subvolumes =
              lib.mapAttrs
                (_: mountpoint: {
                  inherit mountpoint;
                  mountOptions = [
                    "compress=zstd:1"
                    "noatime"
                  ];
                })
                {
                  "@root" = "/";
                  "@home" = "/home";
                  "@nix" = "/nix";
                  "@docker" = "/var/lib/docker";
                  "@log" = "/var/log";
                  "@root-snapshots" = "/.snapshots";
                  "@home-snapshots" = "/home/.snapshots";
                };
          };
        };
      };
    };
  };
}
