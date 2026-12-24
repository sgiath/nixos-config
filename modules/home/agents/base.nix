{
  config,
  lib,
  pkgs,
  ...
}:
{
  config = lib.mkIf config.sgiath.agents.enable {
    # Copy real files into `~/.agents/skills` (matching `antigravity.nix`) so
    # Antigravity's `read_file` can read explicit `~/.agents/skills/...` paths
    # without hitting its `/nix/store/` symlink protection block.
    home.activation.agentSkills = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
      skillsDir=${lib.escapeShellArg "${config.home.homeDirectory}/.agents/skills"}
      if [[ -L $skillsDir ]]; then
        run rm -f "$skillsDir"
      fi
      run mkdir -p "$skillsDir"
      run ${lib.getExe pkgs.rsync} -aL --checksum --delete --chmod=u+w ${lib.escapeShellArg "${./skills}/"} "$skillsDir/"
    '';
    home.sessionVariables.GROK_SANDBOX = "off";

    home.packages = [
      pkgs.python3
      pkgs.uv
      pkgs.sgiath.bird
      pkgs.nodejs
      pkgs.bun
      pkgs.sysstat
      pkgs.postgresql
      pkgs.valkey
      pkgs.poppler-utils
      pkgs.hyperfine

      # formatters and linters agents call directly, outside `nix develop`
      pkgs.nixfmt
      pkgs.shfmt
      pkgs.shellcheck

      # agents
      pkgs.llm-agents.grok

      # tools
      pkgs.llm-agents.qmd
      pkgs.wrangler

      # Hermes
      pkgs.llm-agents.hermes-agent
    ]
    # Upstream ships only an amd64 Linux build; keep the x86_64 guard rather than relying on pkgs.sgiath filtering.
    ++ (lib.optionals pkgs.stdenv.hostPlatform.isx86_64 [
      pkgs.sgiath.whiteboard
    ])
    ++ (lib.optionals config.sgiath.roles.desktop.enable [
      pkgs.llm-agents.grok-bot
      pkgs.llm-agents.hermes-desktop
    ]);

    programs.mcp = {
      enable = true;
      servers = {
        executor.url = "https://executor.sgiath.dev/mcp";
      };
    };
  };
}
