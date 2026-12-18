{
  config,
  lib,
  pkgs,
  ...
}:
{
  config = lib.mkIf config.sgiath.agents.enable {
    # `agy`; T3 Code picks it up from PATH as its Antigravity provider.
    programs.antigravity-cli = {
      enable = true;
      package = pkgs.llm-agents.antigravity-cli;
      # ~/.gemini/AGENTS.md and ~/.gemini/config/mcp_config.json; T3 Code
      # symlinks those plus ~/.gemini/config/skills into its own Antigravity
      # profile (GEMINI_HOME).
      context.AGENTS = ./AGENTS.md;
      mcpServers = {
        # Antigravity CLI 1.5.13 does not run MCP OAuth on Streamable HTTP
        # (executor returns 401 Unauthorized on initialize), so bridge it
        # through Nix-pinned mcp-remote; switch to serverUrl once agy handles
        # MCP OAuth natively.
        executor = {
          command = lib.getExe pkgs.llm-agents.mcp-remote;
          args = [
            config.programs.mcp.servers.executor.url
          ];
        };
      };
    };

    # Home Manager's `programs.antigravity-cli.skills` deploys symlinks under
    # `~/.gemini/antigravity-cli/skills`, which fails in two ways:
    # 1. T3 Code launches `agy` with `--app-data-dir antigravity-acp`, where
    #    ACP only discovers global skills under `config/skills`
    #    (https://github.com/nix-community/home-manager/issues/10049).
    # 2. Antigravity's `read_file` resolves symlinks and rejects `/nix/store/`
    #    targets (`Matches hardcoded system protection boundary rule`), so
    #    `home.file` symlinks fail on every global skill read.
    # Copy real files into `~/.gemini/config/skills` after `linkGeneration`
    # instead (UPSTREAM-WORKAROUNDS.md `home-manager-antigravity-skills-dir`).
    home.activation.antigravitySkills = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
      skillsDir=${lib.escapeShellArg "${config.home.homeDirectory}/.gemini/config/skills"}
      if [[ -L $skillsDir ]]; then
        run rm -f "$skillsDir"
      fi
      run mkdir -p "$skillsDir"
      run ${lib.getExe pkgs.rsync} -aL --checksum --delete --chmod=u+w ${lib.escapeShellArg "${./skills}/"} "$skillsDir/"
    '';
  };
}
