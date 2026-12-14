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

    # Home Manager's `programs.antigravity-cli.skills` deploys to
    # `~/.gemini/antigravity-cli/skills`. Standalone `agy` scans both that path
    # and `~/.gemini/config/skills`, but T3 Code launches `agy` with
    # `--app-data-dir antigravity-acp`, where ACP only discovers skills under
    # `config/skills` (https://github.com/nix-community/home-manager/issues/10049;
    # UPSTREAM-WORKAROUNDS.md `home-manager-antigravity-skills-dir`). Deploy to
    # `~/.gemini/config/skills` instead; switch back to
    # `programs.antigravity-cli.skills` once upstream moves `antigravitySkillsDir`
    # (or Antigravity ACP scans `antigravity-cli/skills`).
    home.file.".gemini/config/skills" = {
      source = ./skills;
      recursive = true;
    };
  };
}
