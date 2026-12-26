{
  config,
  lib,
  pkgs,
  ...
}:
let
  # The CrazyEgg home repository (~/develop/crazyegg/home) is checked out on
  # every CrazyEgg machine and shares one hub repository on Vesta; bin/sync
  # merges the hub into the checkout and pushes local commits.
  homeRepo = "${config.home.homeDirectory}/develop/crazyegg/home";
  coreRepo = "${config.home.homeDirectory}/develop/crazyegg/core_v2";

  warmCore = pkgs.writeShellApplication {
    name = "crazyegg-warm-core";
    runtimeInputs = [
      config.programs.direnv.package
      pkgs.coreutils
      pkgs.git
      pkgs.openssh
      pkgs.util-linux
    ];
    text = builtins.readFile ./warm-core.sh;
  };
in
{
  config = lib.mkIf config.sgiath.work.crazyegg.enable {
    home.packages = [
      # boat.dev sandboxes for ephemeral dev environments (sc-85759); the home
      # repository's bin/boat-task drives it.
      pkgs.sgiath.boat
      pkgs.kubectl
      (lib.hiPrio (
        pkgs.python3.withPackages (ps: [
          ps.boto3
          ps.pyyaml
        ])
      ))
    ]
    ++ lib.optionals config.sgiath.roles.desktop.enable [
      pkgs.google-chrome
    ];

    # core_v2's devenv.nix uses nixpkgs' default pnpm 12, which spawns frontend
    # scripts in a new process group and breaks playwright:local's PGID check
    # (core_v2 pins pnpm 11.7.0). Seed the gitignored devenv.local.nix if absent
    # so wt step copy-ignored propagates pnpm_11 into new worktrees.
    home.activation.crazyeggCoreV2DevenvLocal = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
      coreDir=${lib.escapeShellArg "${config.home.homeDirectory}/develop/crazyegg/core_v2"}
      localNix="$coreDir/devenv.local.nix"
      if [[ -e "$coreDir/.git" && ! -e "$localNix" ]]; then
        run install -m 0644 ${pkgs.writeText "core_v2-devenv.local.nix" ''
          { lib, pkgs, ... }:
          {
            languages.javascript.pnpm.package = lib.mkForce pkgs.pnpm_11;
          }
        ''} "$localNix"
      fi
    '';

    systemd.user.services.crazyegg-home-sync = {
      Unit = {
        Description = "Sync the CrazyEgg home repository with its hub";
        ConditionPathExists = "${homeRepo}/bin/sync";
      };
      Service = {
        Type = "oneshot";
        ExecStart = "${homeRepo}/bin/sync --quiet";
        Environment = [
          "PATH=${
            lib.makeBinPath [
              pkgs.bash
              pkgs.coreutils
              pkgs.diffutils
              pkgs.findutils
              pkgs.gawk
              pkgs.git
              pkgs.gnugrep
              pkgs.gnupg
              pkgs.gnused
              pkgs.openssh
              pkgs.python3
              pkgs.util-linux
            ]
          }"
          "SSH_AUTH_SOCK=%t/gnupg/S.gpg-agent.ssh"
        ];
        # bin/sync waits up to 5 min for the save lock, then fetch, signing and
        # push each have their own timeouts.
        TimeoutStartSec = "15min";
      };
    };
    systemd.user.timers.crazyegg-home-sync = {
      Unit.Description = "Sync the CrazyEgg home repository every 2 minutes";
      Timer = {
        OnBootSec = "1min";
        OnUnitActiveSec = "2min";
      };
      Install.WantedBy = [ "timers.target" ];
    };

    # `wt` seeds a new worktree's deps and _build from the primary checkout, so
    # an unbuilt one makes every worktree compile core_v2 from nothing.
    systemd.user.services.crazyegg-warm-core = lib.mkIf config.sgiath.work.crazyegg.warmCore.enable {
      Unit = {
        Description = "Update and build the primary core_v2 checkout";
        ConditionPathExists = "${coreRepo}/.git";
      };
      Service = {
        Type = "oneshot";
        ExecStart = "${lib.getExe warmCore} ${coreRepo} foundation app_web admin_web auth ai worker";
        # devenv and nix come from the profile, as in an agent's shell.
        Environment = [
          "PATH=${config.home.profileDirectory}/bin:/run/current-system/sw/bin"
          "SSH_AUTH_SOCK=%t/gnupg/S.gpg-agent.ssh"
        ];
        Nice = 19;
        IOSchedulingClass = "idle";
        TimeoutStartSec = "3h";
      };
    };
    systemd.user.timers.crazyegg-warm-core = lib.mkIf config.sgiath.work.crazyegg.warmCore.enable {
      Unit.Description = "Build the primary core_v2 checkout before the morning triage";
      Timer = {
        # Triage starts creating worktrees at 06:30 UTC.
        OnCalendar = "*-*-* 04:30:00 UTC";
        # Ceres is often off overnight; build after its next start instead.
        Persistent = true;
      };
      Install.WantedBy = [ "timers.target" ];
    };
  };
}
