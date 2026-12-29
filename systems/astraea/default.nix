{
  imports = [
    ./hardware.nix
    ./disko.nix
    ./maintenance.nix
  ];

  networking.hostName = "astraea";
  home-manager.users.sgiath.imports = [ ./home ];

  sgiath = {
    enable = true;
    hardware.gpu = "intel";
    roles = {
      desktop.enable = true;
      laptop.enable = true;
    };
  };

  virtualisation.docker.enable = true;
}
