{
  inputs = {
    # Wallpapers and other images are Git LFS objects; without this a
    # revision-pinned git+file:// reference fetches the pointer files.
    self.lfs = true;

    nixpkgs-master.url = "github:NixOS/nixpkgs/master";
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    # nixpkgs-stable.url = "github:NixOS/nixpkgs/nixos-26.05";
    nixpkgs-ksa.url = "github:Leha44581/nixpkgs/ksa";

    home-manager.url = "github:nix-community/home-manager";

    stylix = {
      url = "github:danth/stylix";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    nix-index-database = {
      url = "github:nix-community/nix-index-database";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    disko = {
      url = "github:nix-community/disko";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    hyprland.url = "github:hyprwm/Hyprland/v0.57.2";
    hyprland-plugins = {
      url = "github:hyprwm/hyprland-plugins";
      inputs.hyprland.follows = "hyprland";
    };

    noctalia.url = "github:noctalia-dev/noctalia/v5.6.0";

    btc-clients = {
      url = "github:emmanuelrosa/btc-clients-nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    sops-nix = {
      url = "github:Mic92/sops-nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    nix-gaming = {
      url = "github:fufexan/nix-gaming";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    foundryvtt = {
      url = "github:reckenrode/nix-foundryvtt";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    prismlauncher = {
      url = "github:PrismLauncher/PrismLauncher";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    # https://forgejo.ellis.link/continuwuation/continuwuity/releases
    # v26.9.1
    continuwuity = {
      url = "git+https://forgejo.ellis.link/continuwuation/continuwuity?rev=046074bbc2c8d1af6dd86f93e1c512fbd8b78da8";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    zen-browser = {
      url = "github:0xc000022070/zen-browser-flake";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    helium = {
      url = "github:oxcl/nix-flake-helium-browser";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    worktrunk = {
      url = "github:max-sixty/worktrunk/v0.83.0";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    hex = {
      url = "github:anomalyco/hex/v3.6.1";
      inputs.nixpkgs.follows = "nixpkgs";
      inputs.home-manager.follows = "home-manager";
    };

    comfyui.url = "github:utensils/comfyui-nix/v0.44.0";

    # NVIDIA DGX Spark (GB10, aarch64): NVIDIA 6.17 kernel, open driver, CUDA, ConnectX-7.
    dgx-spark = {
      url = "github:graham33/nixos-dgx-spark";
      inputs.nixpkgs.follows = "nixpkgs";
      inputs.disko.follows = "disko";
    };

    # LLM tools

    delta = {
      url = "github:zed-industries/delta-nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    llm-agents = {
      url = "github:numtide/llm-agents.nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    # CLIProxyAPI's model catalog; services/cliproxyapi.nix adds models to it.
    cliproxy-models = {
      url = "github:router-for-me/models";
      flake = false;
    };

    hermes-agent = {
      url = "github:NousResearch/hermes-agent/v0.23.6";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    herdr = {
      url = "github:herdrdev/herdr/v0.9.5";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  nixConfig = {
    extra-substituters = [
      "https://nix-community.cachix.org"
      "https://nixpkgs-wayland.cachix.org"
      "https://hyprland.cachix.org"
      "https://nix-gaming.cachix.org"
      "https://zed.cachix.org"
      "https://noctalia.cachix.org"
      "https://comfyui.cachix.org"
      # LLM agents
      "https://cache.numtide.com"
      "https://prismlauncher.cachix.org"
    ];
    extra-trusted-public-keys = [
      "nix-community.cachix.org-1:mB9FSh9qf2dCimDSUo8Zy7bkq5CX+/rkCWyvRCYg3Fs="
      "nixpkgs-wayland.cachix.org-1:3lwxaILxMRkVhehr5StQprHdEo4IrE8sRho9R9HOLYA="
      "hyprland.cachix.org-1:a7pgxzMz7+chwVL3/pzj6jIBMioiJM7ypFP8PwtkuGc="
      "nix-gaming.cachix.org-1:nbjlureqMbRAxR1gJ/f3hxemL9svXaZF/Ees8vCUUs4="
      "zed.cachix.org-1:/pHQ6dpMsAZk2DiP4WCL0p9YDNKWj2Q5FL20bNmw1cU="
      "noctalia.cachix.org-1:pCOR47nnMEo5thcxNDtzWpOxNFQsBRglJzxWPp3dkU4="
      "comfyui.cachix.org-1:33mf9VzoIjzVbp0zwj+fT51HG0y31ZTK3nzYZAX0rec="
      # LLM agents
      "niks3.numtide.com-1:DTx8wZduET09hRmMtKdQDxNNthLQETkc/yaX7M4qK0g="
      "prismlauncher.cachix.org-1:9/n/FGyABA2jLUVfY+DEp4hKds/rwO+SCOtbOkDzd+c="
    ];
  };

  outputs =
    { self, nixpkgs, ... }@inputs:
    let
      inherit (nixpkgs) lib;

      systems = [
        "x86_64-linux"
        "aarch64-linux"
      ];
      forAllSystems = lib.genAttrs systems;

      allOverlays = import ./overlays { inherit inputs; };

      pkgsFor =
        system:
        import nixpkgs {
          inherit system;
          config.allowUnfree = true;
          overlays = allOverlays;
        };

      externalNixosModules = with inputs; [
        hyprland.nixosModules.default
        disko.nixosModules.disko
        sops-nix.nixosModules.sops
        stylix.nixosModules.stylix
        hermes-agent.nixosModules.default
        foundryvtt.nixosModules.foundryvtt
        nix-gaming.nixosModules.pipewireLowLatency
        nix-gaming.nixosModules.platformOptimizations
        nix-gaming.nixosModules.wine
        comfyui.nixosModules.default
        dgx-spark.nixosModules.dgx-spark
      ];

      externalHomeModules = with inputs; [
        hyprland.homeManagerModules.default
        sops-nix.homeManagerModules.sops
        nix-index-database.homeModules.nix-index
        stylix.homeModules.stylix
        hex.homeManagerModules.default
        worktrunk.homeModules.default
      ];

      mkHost =
        hostDir:
        nixpkgs.lib.nixosSystem {
          # Every host declares nixpkgs.hostPlatform; omit legacy `system`.
          specialArgs = { inherit inputs; };
          modules = [
            hostDir
            (
              { pkgs, ... }:
              {
                nixpkgs.config.allowUnfree = true;
                nixpkgs.overlays = allOverlays;

                system.configurationRevision = lib.mkIf (self ? rev) self.rev;
                nix.registry.self.flake = self;
                nix.package = lib.mkDefault pkgs.nixVersions.latest;

                home-manager = {
                  useGlobalPkgs = true;
                  useUserPackages = false;
                  extraSpecialArgs = { inherit inputs; };
                  sharedModules = externalHomeModules ++ [ ./modules/home ];
                };
              }
            )
            ./modules/nixos
          ]
          ++ externalNixosModules
          ++ [ inputs.home-manager.nixosModules.home-manager ];
        };

      liveSystem = mkHost ./systems/live;
    in
    {
      nixosConfigurations = lib.genAttrs [
        "ceres"
        "pallas"
        "vesta"
        "juno1"
        "hygiea"
      ] (host: mkHost ./systems/${host});

      packages = forAllSystems (
        system:
        let
          pkgs = pkgsFor system;
        in
        lib.filterAttrs (_: lib.meta.availableOn pkgs.stdenv.hostPlatform) pkgs.sgiath
        // lib.optionalAttrs (system == "x86_64-linux") {
          live-iso = liveSystem.config.system.build.isoImage;
        }
      );

      checks = forAllSystems (system: import ./checks (pkgsFor system));

      devShells = forAllSystems (system: {
        default = (pkgsFor system).callPackage ./shells { };
      });

      formatter = forAllSystems (system: (pkgsFor system).nixfmt-tree);
    };
}
